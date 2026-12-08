"""Public catalogue queries: only approved products from approved sellers, with filters and search."""
from decimal import Decimal, InvalidOperation

from flask import current_app
from sqlalchemy import and_, exists, or_, select
from sqlalchemy.orm import selectinload

from ..extensions import db
from ..models import (ATTR_COLOUR, ATTR_MATERIAL, PRODUCT_APPROVED, SELLER_APPROVED, AttributeTerm, Category,
                      Product, ProductVariant, SellerProfile, MANUFACTURING_TYPES)
from .text import like_escape

SORTS = {
    "newest": (Product.published_at.desc(), Product.id.desc()),
    "price_asc": (Product.min_price.asc(), Product.id.desc()),
    "price_desc": (Product.min_price.desc(), Product.id.desc()),
    "name": (Product.name.asc(),),
}
SORT_LABELS = (("newest", "Newest"), ("price_asc", "Price: low to high"),
               ("price_desc", "Price: high to low"), ("name", "Name: A–Z"))


def public_products_query():
    return (select(Product).join(SellerProfile, Product.seller_id == SellerProfile.id)
            .where(Product.status == PRODUCT_APPROVED, Product.is_available.is_(True),
                   SellerProfile.status == SELLER_APPROVED)
            .options(selectinload(Product.variants), selectinload(Product.images), selectinload(Product.category)))


def _decimal(value):
    try:
        d = Decimal(str(value).strip())
        return d if d >= 0 else None
    except (InvalidOperation, ValueError, AttributeError):
        return None


def parse_filters(args):
    """Normalise request.args into a filter dict (invalid values are ignored)."""
    page = args.get("page", 1, type=int) or 1
    return {
        "q": (args.get("q") or "").strip()[:100],
        "category": (args.get("category") or "").strip(),
        "material": [s for s in args.getlist("material") if s],
        "colour": [s for s in args.getlist("colour") if s],
        "type": args.get("type") if args.get("type") in dict(MANUFACTURING_TYPES) else "",
        "min_price": _decimal(args.get("min_price")) if args.get("min_price") else None,
        "max_price": _decimal(args.get("max_price")) if args.get("max_price") else None,
        "in_stock": args.get("in_stock") == "1",
        "sort": args.get("sort") if args.get("sort") in SORTS else "newest",
        "page": max(page, 1),
    }


def search_products(filters):
    stmt = public_products_query()

    if filters["q"]:
        like = f"%{like_escape(filters['q'])}%"
        sku_match = exists().where(ProductVariant.product_id == Product.id, ProductVariant.sku.ilike(like, escape="\\"))
        stmt = stmt.where(or_(Product.name.ilike(like, escape="\\"), Product.description.ilike(like, escape="\\"),
                              sku_match))
    if filters["category"]:
        cat = Category.query.filter_by(slug=filters["category"], is_active=True).first()
        stmt = stmt.where(Product.category_id.in_(cat.descendant_ids() if cat else [-1]))
    if filters["material"]:
        ids = [t.id for t in AttributeTerm.query.filter(AttributeTerm.type == ATTR_MATERIAL,
                                                        AttributeTerm.slug.in_(filters["material"]))]
        stmt = stmt.where(Product.material_id.in_(ids or [-1]))
    if filters["colour"]:
        ids = [t.id for t in AttributeTerm.query.filter(AttributeTerm.type == ATTR_COLOUR,
                                                        AttributeTerm.slug.in_(filters["colour"]))]
        stmt = stmt.where(exists().where(ProductVariant.product_id == Product.id, ProductVariant.is_active.is_(True),
                                         ProductVariant.colour_id.in_(ids or [-1])))
    if filters["type"]:
        stmt = stmt.where(Product.manufacturing_type == filters["type"])
    if filters["min_price"] is not None:
        stmt = stmt.where(Product.max_price >= filters["min_price"])
    if filters["max_price"] is not None:
        stmt = stmt.where(Product.min_price <= filters["max_price"])
    if filters["in_stock"]:
        stmt = stmt.where(exists().where(and_(
            ProductVariant.product_id == Product.id, ProductVariant.is_active.is_(True),
            or_(ProductVariant.track_inventory.is_(False), ProductVariant.stock_qty > 0))))

    stmt = stmt.order_by(*SORTS[filters["sort"]])
    return db.paginate(stmt, page=filters["page"], per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False)


def featured_products(limit=8):
    rows = db.session.execute(public_products_query().where(Product.is_featured.is_(True))
                              .order_by(Product.published_at.desc()).limit(limit)).scalars().all()
    if len(rows) < limit:
        seen = {p.id for p in rows}
        more = db.session.execute(public_products_query().order_by(Product.published_at.desc()).limit(limit * 2)
                                  ).scalars().all()
        rows += [p for p in more if p.id not in seen][: limit - len(rows)]
    return rows


def new_arrivals(limit=8):
    return db.session.execute(public_products_query().order_by(Product.published_at.desc()).limit(limit)
                              ).scalars().all()


def related_products(product, limit=4):
    return db.session.execute(
        public_products_query().where(Product.category_id == product.category_id, Product.id != product.id)
        .order_by(Product.published_at.desc()).limit(limit)).scalars().all()


def facets():
    terms = AttributeTerm.query.filter_by(is_active=True).order_by(AttributeTerm.sort_order, AttributeTerm.name).all()
    return {
        "materials": [t for t in terms if t.type == ATTR_MATERIAL],
        "colours": [t for t in terms if t.type == ATTR_COLOUR],
        "categories": top_level_categories(),
    }


def top_level_categories():
    return (Category.query.filter_by(parent_id=None, is_active=True)
            .order_by(Category.sort_order, Category.name).all())
