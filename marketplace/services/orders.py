"""Order placement with atomic stock decrement, plus cancellation and seller fulfilment updates."""
import secrets
from datetime import datetime

from sqlalchemy import update

from ..extensions import db
from ..models import (ITEM_CANCELLED, ITEM_DELIVERED, ITEM_SHIPPED, ITEM_TRANSITIONS, Order, OrderItem,
                      ProductVariant, StockMovement, utcnow)
from . import cart as cart_service


class OrderError(Exception):
    """User-facing problem while placing/updating an order."""


def _order_number():
    return f"ORD-{datetime.utcnow():%y%m%d}-{secrets.token_hex(3).upper()}"


def place_order(user, address, cart_lines, note=None, payment_method="cod"):
    if not cart_lines:
        raise OrderError("Your cart is empty.")
    totals = cart_service.totals(cart_lines)
    order = Order(order_number=_order_number(), customer_id=user.id, payment_method=payment_method,
                  payment_status="pending", ship_name=address.full_name, ship_phone=address.phone,
                  ship_line1=address.line1, ship_line2=address.line2, ship_city=address.city,
                  ship_state=address.state, ship_pincode=address.pincode, customer_note=(note or None),
                  subtotal=totals["subtotal"], shipping_fee=totals["shipping"], total=totals["total"])
    try:
        db.session.add(order)
        db.session.flush()
        # Lock rows in a stable order to avoid deadlocks between concurrent checkouts.
        for line in sorted(cart_lines, key=lambda l: l.variant.id):
            variant = (db.session.query(ProductVariant).filter_by(id=line.variant.id)
                       .with_for_update().one())
            issue = cart_service.purchasable_issue(variant, line.qty)
            if issue:
                raise OrderError(f"{variant.product.name}: {issue}.")
            if variant.track_inventory:
                result = db.session.execute(
                    update(ProductVariant)
                    .where(ProductVariant.id == variant.id, ProductVariant.stock_qty >= line.qty)
                    .values(stock_qty=ProductVariant.stock_qty - line.qty))
                if result.rowcount != 1:
                    raise OrderError(f"{variant.product.name}: not enough stock.")
                db.session.add(StockMovement(variant_id=variant.id, delta=-line.qty, reason="order",
                                             reference=order.order_number, actor_id=user.id))
            image = variant.product.primary_image
            db.session.add(OrderItem(
                order_id=order.id, variant_id=variant.id, product_id=variant.product_id,
                seller_id=variant.product.seller_id, product_name=variant.product.name,
                variant_title=variant.title, sku=variant.sku, image_path=image.path if image else None,
                unit_price=variant.price, quantity=line.qty, line_total=variant.price * line.qty))
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return order


def _restock(item, actor_id, reason="cancel"):
    variant = db.session.query(ProductVariant).filter_by(id=item.variant_id).with_for_update().one()
    if variant.track_inventory:
        variant.stock_qty += item.quantity
        db.session.add(StockMovement(variant_id=variant.id, delta=item.quantity, reason=reason,
                                     reference=item.order.order_number, actor_id=actor_id))


def cancel_order(order, actor_id):
    """Customer cancellation: only while every item is still 'placed'."""
    if not order.can_cancel:
        raise OrderError("This order has already been processed and can no longer be cancelled here.")
    try:
        for item in order.items:
            _restock(item, actor_id)
            item.fulfilment_status = ITEM_CANCELLED
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise


def update_item_status(item, new_status, actor_id, courier=None, tracking_number=None):
    """Seller/admin fulfilment update, following the allowed transitions."""
    if new_status not in ITEM_TRANSITIONS.get(item.fulfilment_status, ()):
        raise OrderError(f"Cannot move an item from '{item.fulfilment_status}' to '{new_status}'.")
    if new_status == ITEM_SHIPPED:
        if not (courier and tracking_number):
            raise OrderError("Courier and tracking number are required when marking an item as shipped.")
        item.courier, item.tracking_number, item.shipped_at = courier, tracking_number, utcnow()
    if new_status == ITEM_DELIVERED:
        item.delivered_at = utcnow()
    try:
        if new_status == ITEM_CANCELLED:
            _restock(item, actor_id)
        item.fulfilment_status = new_status
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
