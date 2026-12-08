from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import text

from ..extensions import db
from ..forms import ContactForm
from ..models import MANUFACTURING_TYPES, Category, ContactMessage, Product, ROLE_ADMIN
from ..services import catalog
from ..services.mail import send_mail

bp = Blueprint("main", __name__)


@bp.route("/")
def home():
    return render_template("main/home.html", featured=catalog.featured_products(8),
                           new_arrivals=catalog.new_arrivals(4))


def _chips(filters, facets, active_category, base_args):
    """Removable 'active filter' chips: [(label, url_without_that_filter)]."""
    def without(key, value=None):
        args = {k: (list(v) if isinstance(v, list) else v) for k, v in base_args.items()}
        if value is not None and isinstance(args.get(key), list):
            args[key] = [x for x in args[key] if x != value]
        elif value is not None and args.get(key) == value:
            args.pop(key)
        else:
            args.pop(key, None)
        return url_for("main.shop", **args)

    chips = []
    if filters["q"]:
        chips.append((f"“{filters['q']}”", without("q")))
    if active_category:
        chips.append((active_category.name, without("category")))
    names = {t.slug: t.name for t in facets["materials"] + facets["colours"]}
    for key in ("material", "colour"):
        for slug in filters[key]:
            chips.append((names.get(slug, slug), without(key, slug)))
    if filters["type"]:
        chips.append((dict(MANUFACTURING_TYPES)[filters["type"]], without("type")))
    if filters["min_price"] is not None or filters["max_price"] is not None:
        lo = f"₹{filters['min_price']:g}" if filters["min_price"] is not None else "₹0"
        hi = f"₹{filters['max_price']:g}" if filters["max_price"] is not None else "any"
        chips.append((f"{lo} – {hi}", url_for("main.shop", **{k: v for k, v in base_args.items()
                                                              if k not in ("min_price", "max_price")})))
    if filters["in_stock"]:
        chips.append(("In stock", without("in_stock")))
    return chips


@bp.route("/shop")
def shop():
    filters = catalog.parse_filters(request.args)
    page = catalog.search_products(filters)
    facets = catalog.facets()
    active_category = (Category.query.filter_by(slug=filters["category"], is_active=True).first()
                       if filters["category"] else None)
    # query-string for pagination / chip links (everything except `page`)
    base_args = {k: (v if len(v) > 1 or k in ("material", "colour") else v[0])
                 for k, v in request.args.lists() if k != "page" and any(v)}
    for key in ("material", "colour"):
        if key in base_args and not isinstance(base_args[key], list):
            base_args[key] = [base_args[key]]
    return render_template("main/shop.html", page=page, filters=filters, facets=facets, sorts=catalog.SORT_LABELS,
                           active_category=active_category, base_args=base_args,
                           chips=_chips(filters, facets, active_category, base_args))


@bp.route("/category/<slug>")
def category(slug):
    return redirect(url_for("main.shop", category=slug), code=301)


@bp.route("/product/<slug>")
def product_detail(slug):
    product = Product.query.filter_by(slug=slug).first_or_404()
    preview = False
    if not product.is_public:
        owner = (current_user.is_authenticated and current_user.seller_profile
                 and current_user.seller_profile.id == product.seller_id)
        if not (owner or (current_user.is_authenticated and current_user.role == ROLE_ADMIN)):
            abort(404)
        preview = True
    variants = product.active_variants
    variant_data = [{
        "id": v.id, "title": v.title, "sku": v.sku, "price": float(v.price),
        "compare": float(v.compare_at_price) if v.compare_at_price else None,
        "in_stock": v.in_stock, "low": v.is_low_stock, "stock": v.stock_qty if v.track_inventory else None,
        "max": v.max_orderable, "dims": v.display_dimensions, "weight": v.display_weight,
        "colour": v.colour.name if v.colour else None, "finish": v.finish.name if v.finish else None,
        "size": v.size_label, "design": v.design_label,
    } for v in variants]
    return render_template("main/product.html", product=product, variants=variants, variant_data=variant_data,
                           related=catalog.related_products(product), preview=preview)


# ---- static-ish pages -------------------------------------------------------------------------
@bp.route("/about")
def about():
    return render_template("main/about.html")


@bp.route("/contact", methods=["GET", "POST"])
def contact():
    form = ContactForm()
    if request.method == "GET" and current_user.is_authenticated:
        form.name.data, form.email.data = current_user.name, current_user.email
    if form.validate_on_submit():
        db.session.add(ContactMessage(name=form.name.data, email=form.email.data.lower(),
                                      subject=form.subject.data, message=form.message.data))
        db.session.commit()
        send_mail(current_app.config["SUPPORT_EMAIL"], f"[Contact] {form.subject.data}",
                  f"From: {form.name.data} <{form.email.data}>\n\n{form.message.data}")
        flash("Thank you — your message has been sent. We'll get back to you soon.", "success")
        return redirect(url_for("main.contact"))
    return render_template("main/contact.html", form=form)


@bp.route("/healthz")
def healthz():
    """Liveness/readiness probe for nginx, Docker and uptime monitors."""
    try:
        db.session.execute(text("SELECT 1"))
    except Exception:
        return jsonify(status="error", db="down"), 503
    return jsonify(status="ok", db="up")


# ---- legacy URL redirects (the original site used these paths) --------------------------------
@bp.route("/product/<int:id>")
def legacy_product(id):
    product = db.get_or_404(Product, id)
    return redirect(url_for("main.product_detail", slug=product.slug), code=301)


@bp.route("/sign")
def legacy_sign():
    return redirect(url_for("auth.login"), code=301)


@bp.route("/signup")
def legacy_signup():
    return redirect(url_for("auth.register"), code=301)


@bp.route("/seller")
def legacy_seller():
    return redirect(url_for("auth.register_seller"), code=301)
