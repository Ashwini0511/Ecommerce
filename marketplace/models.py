"""Database models for the multi-vendor pottery marketplace (MySQL / InnoDB, utf8mb4).

Money is Numeric(10,2) in INR. Statuses are plain strings validated in the application layer.
"""
from datetime import datetime, timezone
from decimal import Decimal

from flask_login import UserMixin

from .extensions import db


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)  # naive UTC, MySQL DATETIME friendly


# ---- constants -------------------------------------------------------------------------------
ROLE_CUSTOMER, ROLE_SELLER, ROLE_ADMIN = "customer", "seller", "admin"
ROLES = (ROLE_CUSTOMER, ROLE_SELLER, ROLE_ADMIN)

SELLER_PENDING, SELLER_APPROVED, SELLER_REJECTED, SELLER_SUSPENDED = "pending", "approved", "rejected", "suspended"

PRODUCT_DRAFT, PRODUCT_PENDING, PRODUCT_APPROVED, PRODUCT_REJECTED, PRODUCT_ARCHIVED = (
    "draft", "pending", "approved", "rejected", "archived")
PRODUCT_STATUSES = (PRODUCT_DRAFT, PRODUCT_PENDING, PRODUCT_APPROVED, PRODUCT_REJECTED, PRODUCT_ARCHIVED)

MANUFACTURING_TYPES = (("handmade", "Handmade"), ("machine_made", "Machine-made"), ("mixed", "Handmade + machine"))

ATTR_MATERIAL, ATTR_TECHNIQUE, ATTR_COLOUR, ATTR_FINISH = "material", "technique", "colour", "finish"
ATTRIBUTE_TYPES = (ATTR_MATERIAL, ATTR_TECHNIQUE, ATTR_COLOUR, ATTR_FINISH)

ITEM_PLACED, ITEM_CONFIRMED, ITEM_PACKED, ITEM_SHIPPED, ITEM_DELIVERED, ITEM_CANCELLED = (
    "placed", "confirmed", "packed", "shipped", "delivered", "cancelled")
ITEM_STATUSES = (ITEM_PLACED, ITEM_CONFIRMED, ITEM_PACKED, ITEM_SHIPPED, ITEM_DELIVERED, ITEM_CANCELLED)
# Allowed forward transitions for sellers
ITEM_TRANSITIONS = {
    ITEM_PLACED: (ITEM_CONFIRMED, ITEM_CANCELLED),
    ITEM_CONFIRMED: (ITEM_PACKED, ITEM_CANCELLED),
    ITEM_PACKED: (ITEM_SHIPPED, ITEM_CANCELLED),
    ITEM_SHIPPED: (ITEM_DELIVERED,),
    ITEM_DELIVERED: (),
    ITEM_CANCELLED: (),
}


# ---- users & sellers -----------------------------------------------------------------------
class User(UserMixin, db.Model):
    __tablename__ = "user"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(190), nullable=False, unique=True)
    phone = db.Column(db.String(20))
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default=ROLE_CUSTOMER, index=True)
    is_active_flag = db.Column("is_active", db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    last_login_at = db.Column(db.DateTime)

    seller_profile = db.relationship("SellerProfile", back_populates="user", uselist=False)
    addresses = db.relationship("Address", back_populates="user", cascade="all, delete-orphan",
                                order_by="Address.is_default.desc(), Address.id")

    @property
    def is_active(self):  # Flask-Login hook
        return bool(self.is_active_flag)

    @property
    def is_admin(self):
        return self.role == ROLE_ADMIN

    @property
    def is_seller(self):
        return self.role == ROLE_SELLER

    def __repr__(self):
        return f"<User {self.email} ({self.role})>"


class SellerProfile(db.Model):
    __tablename__ = "seller"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, unique=True)
    store_name = db.Column(db.String(100), nullable=False)
    owner_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    gst = db.Column(db.String(30), unique=True)
    city = db.Column(db.String(80))
    state = db.Column(db.String(80))
    description = db.Column(db.Text)
    status = db.Column(db.String(20), nullable=False, default=SELLER_PENDING, index=True)
    rejection_reason = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    reviewed_at = db.Column(db.DateTime)

    user = db.relationship("User", back_populates="seller_profile")
    products = db.relationship("Product", back_populates="seller", lazy="dynamic")

    @property
    def is_approved(self):
        return self.status == SELLER_APPROVED


# ---- catalogue -------------------------------------------------------------------------------
class Category(db.Model):
    __tablename__ = "category"
    id = db.Column(db.Integer, primary_key=True)
    parent_id = db.Column(db.Integer, db.ForeignKey("category.id"), index=True)
    name = db.Column(db.String(100), nullable=False)
    slug = db.Column(db.String(120), nullable=False, unique=True)
    description = db.Column(db.String(300))
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    parent = db.relationship("Category", remote_side=[id], back_populates="children")
    children = db.relationship("Category", back_populates="parent", order_by="Category.sort_order, Category.name")

    def descendant_ids(self):
        ids, frontier = {self.id}, [self]
        while frontier:
            node = frontier.pop()
            for child in node.children:
                if child.id not in ids:
                    ids.add(child.id)
                    frontier.append(child)
        return ids

    @property
    def path(self):
        return f"{self.parent.name} › {self.name}" if self.parent else self.name


class AttributeTerm(db.Model):
    """Admin-managed lookup values (material, technique, colour, finish) that drive filters."""
    __tablename__ = "attribute_term"
    __table_args__ = (db.UniqueConstraint("type", "slug", name="uq_attribute_type_slug"),)
    id = db.Column(db.Integer, primary_key=True)
    type = db.Column(db.String(20), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False)
    slug = db.Column(db.String(100), nullable=False)
    hex = db.Column(db.String(7))
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class Product(db.Model):
    __tablename__ = "product"
    id = db.Column(db.Integer, primary_key=True)
    seller_id = db.Column(db.Integer, db.ForeignKey("seller.id"), nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"), nullable=False, index=True)
    material_id = db.Column(db.Integer, db.ForeignKey("attribute_term.id"))
    technique_id = db.Column(db.Integer, db.ForeignKey("attribute_term.id"))
    name = db.Column(db.String(150), nullable=False)
    slug = db.Column(db.String(190), nullable=False, unique=True)
    description = db.Column(db.Text)
    manufacturing_type = db.Column(db.String(20), nullable=False, default="handmade", index=True)
    height_cm = db.Column(db.Numeric(6, 1))
    width_cm = db.Column(db.Numeric(6, 1))
    depth_cm = db.Column(db.Numeric(6, 1))
    weight_g = db.Column(db.Integer)
    is_customisable = db.Column(db.Boolean, nullable=False, default=False)
    is_available = db.Column(db.Boolean, nullable=False, default=True)
    is_featured = db.Column(db.Boolean, nullable=False, default=False)
    status = db.Column(db.String(20), nullable=False, default=PRODUCT_DRAFT)
    rejection_reason = db.Column(db.String(500))
    min_price = db.Column(db.Numeric(10, 2), index=True)
    max_price = db.Column(db.Numeric(10, 2))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    published_at = db.Column(db.DateTime)
    reviewed_at = db.Column(db.DateTime)

    __table_args__ = (db.Index("ix_product_status_created", "status", "created_at"),)

    seller = db.relationship("SellerProfile", back_populates="products")
    category = db.relationship("Category")
    material = db.relationship("AttributeTerm", foreign_keys=[material_id])
    technique = db.relationship("AttributeTerm", foreign_keys=[technique_id])
    variants = db.relationship("ProductVariant", back_populates="product", cascade="all, delete-orphan",
                               order_by="ProductVariant.sort_order, ProductVariant.id")
    images = db.relationship("ProductImage", back_populates="product", cascade="all, delete-orphan",
                             order_by="ProductImage.is_primary.desc(), ProductImage.sort_order, ProductImage.id")

    @property
    def active_variants(self):
        return [v for v in self.variants if v.is_active]

    @property
    def primary_image(self):
        gallery = [i for i in self.images if i.variant_id is None] or self.images
        return gallery[0] if gallery else None

    @property
    def in_stock(self):
        return any(v.in_stock for v in self.active_variants)

    @property
    def is_public(self):
        return (self.status == PRODUCT_APPROVED and self.is_available
                and self.seller is not None and self.seller.is_approved)

    def refresh_price_range(self):
        prices = [v.price for v in self.active_variants if v.price is not None]
        self.min_price = min(prices) if prices else None
        self.max_price = max(prices) if prices else None

    @property
    def has_price_range(self):
        return self.min_price is not None and self.max_price is not None and self.min_price != self.max_price

    def __repr__(self):
        return f"<Product {self.slug}>"


class ProductVariant(db.Model):
    """Every product has at least one variant: SKU, price, stock, dimensions and weight live here."""
    __tablename__ = "product_variant"
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False, index=True)
    sku = db.Column(db.String(64), nullable=False, unique=True)
    title = db.Column(db.String(150), nullable=False, default="Standard")
    size_label = db.Column(db.String(60))
    design_label = db.Column(db.String(80))
    colour_id = db.Column(db.Integer, db.ForeignKey("attribute_term.id"), index=True)
    finish_id = db.Column(db.Integer, db.ForeignKey("attribute_term.id"))
    price = db.Column(db.Numeric(10, 2), nullable=False)
    compare_at_price = db.Column(db.Numeric(10, 2))
    stock_qty = db.Column(db.Integer, nullable=False, default=0)
    low_stock_threshold = db.Column(db.Integer, nullable=False, default=3)
    track_inventory = db.Column(db.Boolean, nullable=False, default=True)
    height_cm = db.Column(db.Numeric(6, 1))
    width_cm = db.Column(db.Numeric(6, 1))
    depth_cm = db.Column(db.Numeric(6, 1))
    weight_g = db.Column(db.Integer)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0)

    product = db.relationship("Product", back_populates="variants")
    colour = db.relationship("AttributeTerm", foreign_keys=[colour_id])
    finish = db.relationship("AttributeTerm", foreign_keys=[finish_id])

    @property
    def in_stock(self):
        return self.is_active and (not self.track_inventory or self.stock_qty > 0)

    @property
    def is_low_stock(self):
        return self.track_inventory and 0 < self.stock_qty <= self.low_stock_threshold

    @property
    def max_orderable(self):
        return self.stock_qty if self.track_inventory else 20

    @property
    def discount_percent(self):
        if self.compare_at_price and self.compare_at_price > self.price:
            return int((Decimal(1) - self.price / self.compare_at_price) * 100)
        return 0

    @property
    def display_dimensions(self):
        h = self.height_cm if self.height_cm is not None else self.product.height_cm
        w = self.width_cm if self.width_cm is not None else self.product.width_cm
        d = self.depth_cm if self.depth_cm is not None else self.product.depth_cm
        parts = [f"{x:g}" for x in (h, w, d) if x is not None]
        return " × ".join(parts) + " cm" if parts else None

    @property
    def display_weight(self):
        grams = self.weight_g if self.weight_g is not None else self.product.weight_g
        if grams is None:
            return None
        return f"{grams / 1000:g} kg" if grams >= 1000 else f"{grams} g"


class ProductImage(db.Model):
    __tablename__ = "product_image"
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False, index=True)
    variant_id = db.Column(db.Integer, db.ForeignKey("product_variant.id"))
    path = db.Column(db.String(255), nullable=False)  # relative to /static
    alt_text = db.Column(db.String(200))
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    is_primary = db.Column(db.Boolean, nullable=False, default=False)

    product = db.relationship("Product", back_populates="images")


class StockMovement(db.Model):
    """Audit trail for every stock change."""
    __tablename__ = "stock_movement"
    id = db.Column(db.Integer, primary_key=True)
    variant_id = db.Column(db.Integer, db.ForeignKey("product_variant.id"), nullable=False, index=True)
    delta = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(30), nullable=False)  # order | cancel | adjustment | restock
    reference = db.Column(db.String(60))
    actor_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


# ---- addresses & orders -----------------------------------------------------------------------
class Address(db.Model):
    __tablename__ = "address"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    full_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    line1 = db.Column(db.String(200), nullable=False)
    line2 = db.Column(db.String(200))
    city = db.Column(db.String(80), nullable=False)
    state = db.Column(db.String(80), nullable=False)
    pincode = db.Column(db.String(6), nullable=False)
    is_default = db.Column(db.Boolean, nullable=False, default=False)

    user = db.relationship("User", back_populates="addresses")

    def one_line(self):
        parts = [self.line1, self.line2, self.city, self.state, self.pincode]
        return ", ".join(p for p in parts if p)


class Order(db.Model):
    __tablename__ = "customer_order"
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(30), nullable=False, unique=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    payment_method = db.Column(db.String(20), nullable=False, default="cod")
    payment_status = db.Column(db.String(20), nullable=False, default="pending")
    ship_name = db.Column(db.String(100), nullable=False)
    ship_phone = db.Column(db.String(20), nullable=False)
    ship_line1 = db.Column(db.String(200), nullable=False)
    ship_line2 = db.Column(db.String(200))
    ship_city = db.Column(db.String(80), nullable=False)
    ship_state = db.Column(db.String(80), nullable=False)
    ship_pincode = db.Column(db.String(6), nullable=False)
    customer_note = db.Column(db.String(500))
    subtotal = db.Column(db.Numeric(10, 2), nullable=False)
    shipping_fee = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    total = db.Column(db.Numeric(10, 2), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    customer = db.relationship("User")
    items = db.relationship("OrderItem", back_populates="order", cascade="all, delete-orphan",
                            order_by="OrderItem.id")

    @property
    def status(self):
        """Roll-up of per-seller item statuses."""
        statuses = {i.fulfilment_status for i in self.items}
        if not statuses:
            return ITEM_PLACED
        if statuses == {ITEM_CANCELLED}:
            return ITEM_CANCELLED
        live = statuses - {ITEM_CANCELLED}
        if live == {ITEM_DELIVERED}:
            return ITEM_DELIVERED
        if ITEM_SHIPPED in live or ITEM_DELIVERED in live:
            return "partially_shipped" if live != {ITEM_SHIPPED} else ITEM_SHIPPED
        for s in (ITEM_PACKED, ITEM_CONFIRMED):
            if live == {s}:
                return s
        return ITEM_PLACED if ITEM_PLACED in live else ITEM_CONFIRMED

    @property
    def can_cancel(self):
        return all(i.fulfilment_status == ITEM_PLACED for i in self.items) and bool(self.items)

    def ship_address_one_line(self):
        parts = [self.ship_line1, self.ship_line2, self.ship_city, self.ship_state, self.ship_pincode]
        return ", ".join(p for p in parts if p)


class OrderItem(db.Model):
    __tablename__ = "order_item"
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("customer_order.id"), nullable=False, index=True)
    variant_id = db.Column(db.Integer, db.ForeignKey("product_variant.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    seller_id = db.Column(db.Integer, db.ForeignKey("seller.id"), nullable=False, index=True)
    product_name = db.Column(db.String(150), nullable=False)
    variant_title = db.Column(db.String(150))
    sku = db.Column(db.String(64), nullable=False)
    image_path = db.Column(db.String(255))
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    line_total = db.Column(db.Numeric(10, 2), nullable=False)
    fulfilment_status = db.Column(db.String(20), nullable=False, default=ITEM_PLACED, index=True)
    courier = db.Column(db.String(80))
    tracking_number = db.Column(db.String(80))
    shipped_at = db.Column(db.DateTime)
    delivered_at = db.Column(db.DateTime)

    order = db.relationship("Order", back_populates="items")
    variant = db.relationship("ProductVariant")
    product = db.relationship("Product")
    seller = db.relationship("SellerProfile")


class ContactMessage(db.Model):
    __tablename__ = "contact_message"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(190), nullable=False)
    subject = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
