import secrets
from decimal import Decimal

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func

from ..extensions import db
from ..forms import ImageUploadForm, ItemStatusForm, NewProductForm, ProductForm, SellerProfileForm, VariantForm
from ..models import (ATTR_COLOUR, ATTR_FINISH, ATTR_MATERIAL, ATTR_TECHNIQUE, ITEM_CANCELLED, ITEM_STATUSES,
                      ITEM_TRANSITIONS, PRODUCT_APPROVED, PRODUCT_DRAFT, PRODUCT_PENDING, PRODUCT_REJECTED,
                      PRODUCT_STATUSES, AttributeTerm, Category, Order, OrderItem, Product, ProductImage,
                      ProductVariant, StockMovement)
from ..security import approved_seller_required, seller_required
from ..services import orders as order_service
from ..services.text import unique_slug
from ..services.uploads import UploadError, delete_image_file, save_product_image

bp = Blueprint("seller", __name__, url_prefix="/seller")

CONTENT_FIELDS = ("name", "description", "category_id", "material_id", "technique_id", "manufacturing_type")


# ---- helpers ----------------------------------------------------------------------------------
def category_choices():
    cats = Category.query.filter_by(is_active=True).all()
    return [(0, "Select a category")] + sorted(((c.id, c.path) for c in cats), key=lambda x: x[1])


def term_choices(kind, empty="—"):
    terms = (AttributeTerm.query.filter_by(type=kind, is_active=True)
             .order_by(AttributeTerm.sort_order, AttributeTerm.name).all())
    return [(0, empty)] + [(t.id, t.name) for t in terms]


def configure_product_form(form):
    form.category_id.choices = category_choices()
    form.material_id.choices = term_choices(ATTR_MATERIAL, "Select material")
    form.technique_id.choices = term_choices(ATTR_TECHNIQUE, "Not specified")
    if hasattr(form, "colour_id"):
        form.colour_id.choices = term_choices(ATTR_COLOUR, "Not specified")
        form.finish_id.choices = term_choices(ATTR_FINISH, "Not specified")
    return form


def configure_variant_form(form):
    form.colour_id.choices = term_choices(ATTR_COLOUR, "Not specified")
    form.finish_id.choices = term_choices(ATTR_FINISH, "Not specified")
    return form


def profile():
    return current_user.seller_profile


def owned_product(product_id):
    return Product.query.filter_by(id=product_id, seller_id=profile().id).first_or_404()


def owned_variant(variant_id):
    variant = db.get_or_404(ProductVariant, variant_id)
    if variant.product.seller_id != profile().id:
        abort(404)
    return variant


def new_sku(product_slug=""):
    base = "".join(ch for ch in product_slug.upper() if ch.isalnum())[:8] or "ITEM"
    while True:
        sku = f"{base}-{secrets.token_hex(2).upper()}"
        if not ProductVariant.query.filter_by(sku=sku).first():
            return sku


def none_if_zero(value):
    return value or None


def apply_variant_form(variant, form, with_dims=True):
    variant.size_label = form.size_label.data or None
    variant.design_label = form.design_label.data or None
    variant.colour_id = none_if_zero(form.colour_id.data)
    variant.finish_id = none_if_zero(form.finish_id.data)
    variant.price = form.price.data
    variant.compare_at_price = form.compare_at_price.data
    variant.track_inventory = bool(form.track_inventory.data)
    for name in ("height_cm", "width_cm", "depth_cm", "weight_g", "low_stock_threshold"):
        if name in ("height_cm", "width_cm", "depth_cm", "weight_g") and not with_dims:
            continue  # first variant inherits the product-level dimensions
        if hasattr(form, name):
            value = getattr(form, name).data
            setattr(variant, name, value if name != "low_stock_threshold" else (3 if value is None else value))
    if hasattr(form, "is_active"):
        variant.is_active = bool(form.is_active.data)


def set_stock(variant, new_qty, reason):
    delta = new_qty - (variant.stock_qty or 0)
    variant.stock_qty = new_qty
    if delta:
        db.session.add(StockMovement(variant_id=variant.id, delta=delta, reason=reason, actor_id=current_user.id))


def default_variant_title(form):
    parts = [form.size_label.data, form.design_label.data]
    colour = dict(form.colour_id.choices).get(form.colour_id.data) if form.colour_id.data else None
    finish = dict(form.finish_id.choices).get(form.finish_id.data) if form.finish_id.data else None
    parts += [colour, finish]
    return " / ".join(p for p in parts if p) or "Standard"


# ---- dashboard --------------------------------------------------------------------------------
@bp.route("/")
@bp.route("/dashboard")
@seller_required
def dashboard():
    p = profile()
    if p is None:
        abort(403)
    counts = dict(db.session.query(Product.status, func.count(Product.id)).filter_by(seller_id=p.id)
                  .group_by(Product.status).all())
    sales = (db.session.query(func.coalesce(func.sum(OrderItem.line_total), 0), func.count(OrderItem.id))
             .filter(OrderItem.seller_id == p.id, OrderItem.fulfilment_status != ITEM_CANCELLED).one())
    open_items = OrderItem.query.filter(OrderItem.seller_id == p.id,
                                        OrderItem.fulfilment_status.in_(("placed", "confirmed", "packed"))).count()
    low_stock = (ProductVariant.query.join(Product).filter(
        Product.seller_id == p.id, ProductVariant.is_active.is_(True), ProductVariant.track_inventory.is_(True),
        ProductVariant.stock_qty <= ProductVariant.low_stock_threshold).order_by(ProductVariant.stock_qty).limit(6).all())
    recent = (OrderItem.query.filter_by(seller_id=p.id).join(Order).order_by(Order.created_at.desc()).limit(5).all())
    return render_template("seller/dashboard.html", profile=p, counts=counts, sales_total=Decimal(sales[0]),
                           sales_count=sales[1], open_items=open_items, low_stock=low_stock, recent=recent)


@bp.route("/profile", methods=["GET", "POST"])
@seller_required
def edit_profile():
    p = profile()
    form = SellerProfileForm(obj=p)
    if form.validate_on_submit():
        form.populate_obj(p)
        db.session.commit()
        flash("Store profile updated.", "success")
        return redirect(url_for("seller.dashboard"))
    return render_template("seller/profile.html", form=form, profile=p)


# ---- products ---------------------------------------------------------------------------------
@bp.route("/products")
@approved_seller_required
def products():
    status = request.args.get("status")
    stmt = db.select(Product).where(Product.seller_id == profile().id)
    if status in PRODUCT_STATUSES:
        stmt = stmt.where(Product.status == status)
    page = db.paginate(stmt.order_by(Product.updated_at.desc()), page=request.args.get("page", 1, type=int),
                       per_page=15, error_out=False)
    return render_template("seller/products.html", page=page, status=status, statuses=PRODUCT_STATUSES)


@bp.route("/products/new", methods=["GET", "POST"])
@approved_seller_required
def product_new():
    form = configure_product_form(NewProductForm())
    if form.validate_on_submit():
        try:
            image_path = save_product_image(form.image.data)
        except UploadError as exc:
            form.image.errors.append(str(exc))
        else:
            product = Product(seller_id=profile().id, name=form.name.data, description=form.description.data,
                              slug=unique_slug(Product, form.name.data, max_length=190),
                              category_id=form.category_id.data, material_id=none_if_zero(form.material_id.data),
                              technique_id=none_if_zero(form.technique_id.data),
                              manufacturing_type=form.manufacturing_type.data, height_cm=form.height_cm.data,
                              width_cm=form.width_cm.data, depth_cm=form.depth_cm.data, weight_g=form.weight_g.data,
                              is_customisable=form.is_customisable.data, is_available=form.is_available.data,
                              status=PRODUCT_DRAFT)
            variant = ProductVariant(sku=form.sku.data or new_sku(product.slug), title=default_variant_title(form),
                                     stock_qty=0)
            apply_variant_form(variant, form, with_dims=False)
            product.variants.append(variant)
            product.images.append(ProductImage(path=image_path, alt_text=product.name, is_primary=True))
            product.refresh_price_range()
            if ProductVariant.query.filter_by(sku=variant.sku).first():
                form.sku.errors.append("This SKU is already in use.")
            else:
                db.session.add(product)
                db.session.flush()
                set_stock(variant, form.stock_qty.data, "restock")
                if request.form.get("submit_for_review"):
                    product.status = PRODUCT_PENDING
                db.session.commit()
                flash("Product submitted for approval." if product.status == PRODUCT_PENDING
                      else "Draft saved. Add more photos or variants, then submit it for approval.", "success")
                return redirect(url_for("seller.product_edit", product_id=product.id))
    return render_template("seller/product_new.html", form=form)


@bp.route("/products/<int:product_id>", methods=["GET", "POST"])
@approved_seller_required
def product_edit(product_id):
    product = owned_product(product_id)
    form = configure_product_form(ProductForm(obj=product))
    if request.method == "GET":
        form.material_id.data = product.material_id or 0
        form.technique_id.data = product.technique_id or 0
    if form.validate_on_submit():
        content_changed = any(
            (getattr(product, f) or 0) != (getattr(form, f).data or 0) if f.endswith("_id")
            else (getattr(product, f) or "") != (getattr(form, f).data or "") for f in CONTENT_FIELDS)
        form.populate_obj(product)
        product.material_id = none_if_zero(form.material_id.data)
        product.technique_id = none_if_zero(form.technique_id.data)
        if content_changed and product.status == PRODUCT_APPROVED:
            product.status = PRODUCT_PENDING  # content edits on a live listing need re-approval
            flash("Your changes were saved and the listing was sent for re-approval. "
                  "It will be hidden from the shop until approved.", "info")
        elif content_changed and product.status == PRODUCT_REJECTED:
            flash("Changes saved. Submit the product again when you are ready.", "success")
        else:
            flash("Product details saved.", "success")
        db.session.commit()
        return redirect(url_for("seller.product_edit", product_id=product.id))
    return render_template("seller/product_edit.html", product=product, form=form,
                           image_form=ImageUploadForm(prefix="img"))


@bp.route("/products/<int:product_id>/submit", methods=["POST"])
@approved_seller_required
def product_submit(product_id):
    product = owned_product(product_id)
    if product.status not in (PRODUCT_DRAFT, PRODUCT_REJECTED):
        flash("This product has already been submitted.", "info")
    elif not product.active_variants:
        flash("Add at least one available variant before submitting.", "danger")
    elif not product.images:
        flash("Add at least one photo before submitting.", "danger")
    else:
        product.status, product.rejection_reason = PRODUCT_PENDING, None
        db.session.commit()
        flash("Submitted for approval. We'll let you know once it's reviewed.", "success")
    return redirect(url_for("seller.product_edit", product_id=product.id))


@bp.route("/products/<int:product_id>/archive", methods=["POST"])
@approved_seller_required
def product_archive(product_id):
    product = owned_product(product_id)
    product.status = "archived"
    db.session.commit()
    flash("Product archived and hidden from the shop.", "success")
    return redirect(url_for("seller.products"))


@bp.route("/products/<int:product_id>/images", methods=["POST"])
@approved_seller_required
def image_add(product_id):
    product = owned_product(product_id)
    form = ImageUploadForm(prefix="img")
    if form.validate_on_submit():
        try:
            path = save_product_image(form.image.data)
        except UploadError as exc:
            flash(str(exc), "danger")
        else:
            db.session.add(ProductImage(product_id=product.id, path=path, alt_text=form.alt_text.data or product.name,
                                        sort_order=len(product.images), is_primary=not product.images))
            db.session.commit()
            flash("Photo added.", "success")
    else:
        for errors in form.errors.values():
            for e in errors:
                flash(e, "danger")
    return redirect(url_for("seller.product_edit", product_id=product.id))


def _owned_image(image_id):
    image = db.get_or_404(ProductImage, image_id)
    if image.product.seller_id != profile().id:
        abort(404)
    return image


@bp.route("/images/<int:image_id>/primary", methods=["POST"])
@approved_seller_required
def image_primary(image_id):
    image = _owned_image(image_id)
    for other in image.product.images:
        other.is_primary = other.id == image.id
    db.session.commit()
    flash("Main photo updated.", "success")
    return redirect(url_for("seller.product_edit", product_id=image.product_id))


@bp.route("/images/<int:image_id>/delete", methods=["POST"])
@approved_seller_required
def image_delete(image_id):
    image = _owned_image(image_id)
    product = image.product
    if len(product.images) <= 1 and product.status in (PRODUCT_APPROVED, PRODUCT_PENDING):
        flash("A listed product needs at least one photo. Add another before deleting this one.", "danger")
    else:
        path, was_primary = image.path, image.is_primary
        db.session.delete(image)
        db.session.flush()
        if was_primary and product.images:
            product.images[0].is_primary = True
        db.session.commit()
        delete_image_file(path)
        flash("Photo deleted.", "success")
    return redirect(url_for("seller.product_edit", product_id=product.id))


# ---- variants ---------------------------------------------------------------------------------
@bp.route("/products/<int:product_id>/variants/new", methods=["GET", "POST"])
@approved_seller_required
def variant_new(product_id):
    product = owned_product(product_id)
    form = configure_variant_form(VariantForm())
    if form.validate_on_submit():
        sku = form.sku.data or new_sku(product.slug)
        if ProductVariant.query.filter_by(sku=sku).first():
            form.sku.errors.append("This SKU is already in use.")
        else:
            variant = ProductVariant(product=product, sku=sku, title=form.title.data, stock_qty=0,
                                     sort_order=len(product.variants))
            apply_variant_form(variant, form)
            db.session.add(variant)
            db.session.flush()
            set_stock(variant, form.stock_qty.data, "restock")
            db.session.flush()
            product.refresh_price_range()
            db.session.commit()
            flash("Variant added.", "success")
            return redirect(url_for("seller.product_edit", product_id=product.id))
    elif request.method == "GET":
        form.low_stock_threshold.data = 3
    return render_template("seller/variant_form.html", form=form, product=product, variant=None)


@bp.route("/variants/<int:variant_id>", methods=["GET", "POST"])
@approved_seller_required
def variant_edit(variant_id):
    variant = owned_variant(variant_id)
    form = configure_variant_form(VariantForm(obj=variant))
    if request.method == "GET":
        form.colour_id.data, form.finish_id.data = variant.colour_id or 0, variant.finish_id or 0
    if form.validate_on_submit():
        sku = form.sku.data or variant.sku
        clash = ProductVariant.query.filter(ProductVariant.sku == sku, ProductVariant.id != variant.id).first()
        if clash:
            form.sku.errors.append("This SKU is already in use.")
        else:
            variant.sku, variant.title = sku, form.title.data
            apply_variant_form(variant, form)
            set_stock(variant, form.stock_qty.data, "adjustment")
            db.session.flush()
            variant.product.refresh_price_range()
            db.session.commit()  # price/stock edits apply immediately (no re-approval)
            flash("Variant saved.", "success")
            return redirect(url_for("seller.product_edit", product_id=variant.product_id))
    return render_template("seller/variant_form.html", form=form, product=variant.product, variant=variant)


# ---- orders -----------------------------------------------------------------------------------
@bp.route("/orders")
@seller_required
def orders():
    status = request.args.get("status")
    stmt = (db.select(OrderItem).join(Order).where(OrderItem.seller_id == profile().id))
    if status in ITEM_STATUSES:
        stmt = stmt.where(OrderItem.fulfilment_status == status)
    page = db.paginate(stmt.order_by(Order.created_at.desc(), OrderItem.id), page=request.args.get("page", 1, type=int),
                       per_page=15, error_out=False)
    return render_template("seller/orders.html", page=page, status=status, statuses=ITEM_STATUSES)


@bp.route("/orders/item/<int:item_id>", methods=["GET", "POST"])
@seller_required
def order_item(item_id):
    item = db.get_or_404(OrderItem, item_id)
    if item.seller_id != profile().id:
        abort(404)
    form = ItemStatusForm()
    form.status.choices = [(s, s.capitalize()) for s in ITEM_TRANSITIONS[item.fulfilment_status]]
    if form.validate_on_submit():
        try:
            order_service.update_item_status(item, form.status.data, current_user.id, form.courier.data,
                                             form.tracking_number.data)
            flash("Order item updated.", "success")
            return redirect(url_for("seller.order_item", item_id=item.id))
        except order_service.OrderError as exc:
            flash(str(exc), "danger")
    elif request.method == "GET":
        form.courier.data, form.tracking_number.data = item.courier, item.tracking_number
    return render_template("seller/order_item.html", item=item, form=form)
