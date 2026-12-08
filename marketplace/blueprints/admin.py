from decimal import Decimal

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func

from ..extensions import db
from ..forms import AttributeForm, CategoryForm, ItemStatusForm, ReasonForm
from ..models import (ATTRIBUTE_TYPES, ITEM_CANCELLED, ITEM_TRANSITIONS, PRODUCT_APPROVED,
                      PRODUCT_PENDING, PRODUCT_REJECTED, PRODUCT_STATUSES, ROLE_ADMIN, ROLES, SELLER_APPROVED,
                      SELLER_PENDING, SELLER_REJECTED, SELLER_SUSPENDED, AttributeTerm, Category, ContactMessage,
                      Order, OrderItem, Product, ProductVariant, SellerProfile, User, utcnow)
from ..security import admin_required
from ..services import orders as order_service
from ..services.mail import send_mail
from ..services.text import unique_slug

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.before_request
@admin_required
def _guard():
    pass


def _page(stmt, per_page=20):
    return db.paginate(stmt, page=request.args.get("page", 1, type=int), per_page=per_page, error_out=False)


@bp.route("/")
def dashboard():
    sales = (db.session.query(func.coalesce(func.sum(OrderItem.line_total), 0))
             .filter(OrderItem.fulfilment_status != ITEM_CANCELLED).scalar())
    stats = {
        "pending_sellers": SellerProfile.query.filter_by(status=SELLER_PENDING).count(),
        "pending_products": Product.query.filter_by(status=PRODUCT_PENDING).count(),
        "live_products": Product.query.filter_by(status=PRODUCT_APPROVED).count(),
        "orders": Order.query.count(),
        "customers": User.query.filter_by(role="customer").count(),
        "sales": Decimal(sales),
        "unread": ContactMessage.query.filter_by(is_read=False).count(),
        "low_stock": ProductVariant.query.filter(ProductVariant.is_active.is_(True),
                                                 ProductVariant.track_inventory.is_(True),
                                                 ProductVariant.stock_qty <= ProductVariant.low_stock_threshold).count(),
    }
    recent = Order.query.order_by(Order.created_at.desc()).limit(6).all()
    return render_template("admin/dashboard.html", stats=stats, recent=recent)


# ---- sellers ----------------------------------------------------------------------------------
@bp.route("/sellers")
def sellers():
    status = request.args.get("status", SELLER_PENDING)
    stmt = db.select(SellerProfile)
    if status != "all":
        stmt = stmt.where(SellerProfile.status == status)
    return render_template("admin/sellers.html", page=_page(stmt.order_by(SellerProfile.created_at.desc())),
                           status=status, reason_form=ReasonForm())


@bp.route("/sellers/<int:seller_id>/<action>", methods=["POST"])
def seller_action(seller_id, action):
    seller = db.get_or_404(SellerProfile, seller_id)
    new_status = {"approve": SELLER_APPROVED, "reject": SELLER_REJECTED, "suspend": SELLER_SUSPENDED,
                  "reinstate": SELLER_APPROVED}.get(action)
    if new_status is None:
        abort(404)
    reason = (request.form.get("reason") or "").strip()
    if action in ("reject", "suspend") and len(reason) < 5:
        flash("Please give a short reason (at least 5 characters).", "danger")
        return redirect(request.referrer or url_for("admin.sellers"))
    seller.status, seller.reviewed_at = new_status, utcnow()
    seller.rejection_reason = reason if action in ("reject", "suspend") else None
    db.session.commit()
    messages = {
        "approve": "Your store has been approved — you can now list products.",
        "reinstate": "Your store has been reinstated.",
        "reject": f"Your seller application was not approved. Reason: {reason}",
        "suspend": f"Your store has been suspended. Reason: {reason}",
    }
    send_mail(seller.user.email, "Update on your seller account", messages[action])
    flash(f"{seller.store_name}: {new_status}.", "success")
    return redirect(request.referrer or url_for("admin.sellers"))


# ---- products ---------------------------------------------------------------------------------
@bp.route("/products")
def products():
    status = request.args.get("status", PRODUCT_PENDING)
    stmt = db.select(Product)
    if status != "all":
        stmt = stmt.where(Product.status == status)
    return render_template("admin/products.html", page=_page(stmt.order_by(Product.updated_at.desc())),
                           status=status, statuses=PRODUCT_STATUSES)


@bp.route("/products/<int:product_id>")
def product_review(product_id):
    product = db.get_or_404(Product, product_id)
    return render_template("admin/product_review.html", product=product, reason_form=ReasonForm())


@bp.route("/products/<int:product_id>/<action>", methods=["POST"])
def product_action(product_id, action):
    product = db.get_or_404(Product, product_id)
    if action == "approve":
        product.status, product.rejection_reason = PRODUCT_APPROVED, None
        product.published_at = product.published_at or utcnow()
        product.reviewed_at = utcnow()
        subject, body = "Your product was approved", f"'{product.name}' is now live on the marketplace."
    elif action == "reject":
        reason = (request.form.get("reason") or "").strip()
        if len(reason) < 5:
            flash("Please give the seller a reason (at least 5 characters).", "danger")
            return redirect(url_for("admin.product_review", product_id=product.id))
        product.status, product.rejection_reason, product.reviewed_at = PRODUCT_REJECTED, reason, utcnow()
        subject, body = "Your product needs changes", f"'{product.name}' was not approved. Reason: {reason}"
    elif action == "feature":
        product.is_featured = not product.is_featured
        db.session.commit()
        flash("Featured flag updated.", "success")
        return redirect(url_for("admin.product_review", product_id=product.id))
    else:
        abort(404)
    db.session.commit()
    send_mail(product.seller.user.email, subject, body)
    flash(f"{product.name}: {product.status}.", "success")
    return redirect(url_for("admin.products"))


# ---- categories & attributes ------------------------------------------------------------------
def _parent_choices(exclude=None):
    banned = exclude.descendant_ids() if exclude else set()
    cats = [c for c in Category.query.order_by(Category.name).all() if c.id not in banned]
    return [(0, "— Top level —")] + sorted(((c.id, c.path) for c in cats), key=lambda x: x[1])


@bp.route("/categories")
def categories():
    tops = Category.query.filter_by(parent_id=None).order_by(Category.sort_order, Category.name).all()
    counts = dict(db.session.query(Product.category_id, func.count(Product.id)).group_by(Product.category_id).all())
    return render_template("admin/categories.html", tops=tops, counts=counts)


@bp.route("/categories/new", methods=["GET", "POST"])
@bp.route("/categories/<int:category_id>", methods=["GET", "POST"])
def category_form(category_id=None):
    category = db.get_or_404(Category, category_id) if category_id else None
    form = CategoryForm(obj=category)
    form.parent_id.choices = _parent_choices(category)
    if request.method == "GET" and category:
        form.parent_id.data = category.parent_id or 0
    if form.validate_on_submit():
        category = category or Category()
        category.name, category.description = form.name.data, form.description.data or None
        category.parent_id = form.parent_id.data or None
        category.sort_order, category.is_active = form.sort_order.data or 0, bool(form.is_active.data)
        if not category.slug:
            category.slug = unique_slug(Category, form.name.data)
        db.session.add(category)
        db.session.commit()
        flash("Category saved.", "success")
        return redirect(url_for("admin.categories"))
    return render_template("admin/form.html", form=form, title="Edit category" if category else "New category",
                           back=url_for("admin.categories"))


@bp.route("/categories/<int:category_id>/delete", methods=["POST"])
def category_delete(category_id):
    category = db.get_or_404(Category, category_id)
    if category.children or Product.query.filter_by(category_id=category.id).count():
        flash("This category has products or sub-categories, so it can't be deleted. Deactivate it instead.", "danger")
    else:
        db.session.delete(category)
        db.session.commit()
        flash("Category deleted.", "success")
    return redirect(url_for("admin.categories"))


@bp.route("/attributes")
def attributes():
    terms = AttributeTerm.query.order_by(AttributeTerm.type, AttributeTerm.sort_order, AttributeTerm.name).all()
    return render_template("admin/attributes.html", groups={t: [x for x in terms if x.type == t] for t in ATTRIBUTE_TYPES})


@bp.route("/attributes/new", methods=["GET", "POST"])
@bp.route("/attributes/<int:term_id>", methods=["GET", "POST"])
def attribute_form(term_id=None):
    term = db.get_or_404(AttributeTerm, term_id) if term_id else None
    form = AttributeForm(obj=term)
    if form.validate_on_submit():
        slug = unique_slug(AttributeTerm, form.name.data) if not term or term.name != form.name.data else term.slug
        clash = AttributeTerm.query.filter(AttributeTerm.type == form.type.data, AttributeTerm.slug == slug,
                                           AttributeTerm.id != (term.id if term else 0)).first()
        if clash:
            form.name.errors.append("A term with this name already exists for that type.")
        else:
            term = term or AttributeTerm()
            term.type, term.name, term.slug = form.type.data, form.name.data, slug
            term.hex = (form.hex.data or None) if form.type.data == "colour" else None
            term.sort_order, term.is_active = form.sort_order.data or 0, bool(form.is_active.data)
            db.session.add(term)
            db.session.commit()
            flash("Saved.", "success")
            return redirect(url_for("admin.attributes"))
    return render_template("admin/form.html", form=form, title="Edit option" if term else "New option",
                           back=url_for("admin.attributes"))


# ---- orders -----------------------------------------------------------------------------------
@bp.route("/orders")
def orders():
    q = (request.args.get("q") or "").strip()
    stmt = db.select(Order)
    if q:
        stmt = stmt.where(Order.order_number.ilike(f"%{q}%"))
    return render_template("admin/orders.html", page=_page(stmt.order_by(Order.created_at.desc())), q=q)


@bp.route("/orders/<number>", methods=["GET", "POST"])
def order_detail(number):
    order = Order.query.filter_by(order_number=number).first_or_404()
    forms = {}
    for item in order.items:
        f = ItemStatusForm(prefix=f"i{item.id}")
        f.status.choices = [(s, s.capitalize()) for s in ITEM_TRANSITIONS[item.fulfilment_status]]
        forms[item.id] = f
    if request.method == "POST":
        item = next((i for i in order.items if str(i.id) == request.form.get("item_id")), None)
        if item is None:
            abort(400)
        f = forms[item.id]
        if f.validate_on_submit():
            try:
                order_service.update_item_status(item, f.status.data, current_user.id, f.courier.data,
                                                 f.tracking_number.data)
                flash("Item updated.", "success")
            except order_service.OrderError as exc:
                flash(str(exc), "danger")
        else:
            flash("Please check the status update form.", "danger")
        return redirect(url_for("admin.order_detail", number=number))
    return render_template("admin/order_detail.html", order=order, forms=forms)


# ---- users & messages -------------------------------------------------------------------------
@bp.route("/users")
def users():
    role = request.args.get("role")
    stmt = db.select(User)
    if role in ROLES:
        stmt = stmt.where(User.role == role)
    return render_template("admin/users.html", page=_page(stmt.order_by(User.created_at.desc())), role=role, roles=ROLES)


@bp.route("/users/<int:user_id>/toggle", methods=["POST"])
def user_toggle(user_id):
    user = db.get_or_404(User, user_id)
    if user.id == current_user.id or user.role == ROLE_ADMIN:
        flash("You can't disable an administrator account here.", "danger")
    else:
        user.is_active_flag = not user.is_active_flag
        db.session.commit()
        flash(f"{user.email}: {'enabled' if user.is_active_flag else 'disabled'}.", "success")
    return redirect(request.referrer or url_for("admin.users"))


@bp.route("/messages")
def messages():
    return render_template("admin/messages.html", page=_page(ContactMessage.query.order_by(
        ContactMessage.created_at.desc()).statement))


@bp.route("/messages/<int:message_id>/read", methods=["POST"])
def message_read(message_id):
    msg = db.get_or_404(ContactMessage, message_id)
    msg.is_read = True
    db.session.commit()
    return redirect(url_for("admin.messages"))
