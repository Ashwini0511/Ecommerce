"""Session-based cart: {variant_id: quantity}. Prices and stock are ALWAYS re-read from the database."""
from dataclasses import dataclass
from decimal import Decimal

from flask import current_app, session

from ..extensions import db
from ..models import ProductVariant

SESSION_KEY = "cart"
MAX_LINE_QTY = 20


@dataclass
class CartLine:
    variant: ProductVariant
    qty: int
    issue: str = ""

    @property
    def product(self):
        return self.variant.product

    @property
    def unit_price(self):
        return self.variant.price

    @property
    def line_total(self):
        return self.variant.price * self.qty


def _raw():
    return session.get(SESSION_KEY, {})


def _save(data):
    session[SESSION_KEY] = data
    session.modified = True


def count():
    return sum(_raw().values())


def clear():
    session.pop(SESSION_KEY, None)


def purchasable_issue(variant, qty=1):
    """Return a human-readable reason this variant can't be bought in this quantity, or ''."""
    product = variant.product
    if not (variant.is_active and product.is_public):
        return "No longer available"
    if variant.track_inventory:
        if variant.stock_qty <= 0:
            return "Out of stock"
        if qty > variant.stock_qty:
            return f"Only {variant.stock_qty} left"
    return ""


def add(variant_id, qty=1):
    """Add to cart; returns (ok, message)."""
    variant = db.session.get(ProductVariant, variant_id)
    if variant is None:
        return False, "That product could not be found."
    data = dict(_raw())
    new_qty = min(data.get(str(variant_id), 0) + max(qty, 1), MAX_LINE_QTY)
    issue = purchasable_issue(variant, new_qty)
    if issue:
        return False, f"{variant.product.name}: {issue}."
    data[str(variant_id)] = new_qty
    _save(data)
    return True, f"Added {variant.product.name} to your cart."


def set_qty(variant_id, qty):
    data = dict(_raw())
    if qty <= 0:
        data.pop(str(variant_id), None)
    else:
        data[str(variant_id)] = min(qty, MAX_LINE_QTY)
    _save(data)


def remove(variant_id):
    set_qty(variant_id, 0)


def lines():
    data = _raw()
    if not data:
        return []
    ids = [int(k) for k in data]
    variants = {v.id: v for v in ProductVariant.query.filter(ProductVariant.id.in_(ids)).all()}
    result = []
    for key, qty in data.items():
        variant = variants.get(int(key))
        if variant is None:
            continue
        result.append(CartLine(variant=variant, qty=qty, issue=purchasable_issue(variant, qty)))
    return result


def shipping_fee(subtotal: Decimal) -> Decimal:
    cfg = current_app.config
    threshold, fee = cfg["FREE_SHIPPING_THRESHOLD"], cfg["SHIPPING_FLAT_FEE"]
    if fee <= 0 or (threshold > 0 and subtotal >= threshold):
        return Decimal("0.00")
    return fee


def totals(cart_lines):
    subtotal = sum((l.line_total for l in cart_lines), Decimal("0.00"))
    fee = shipping_fee(subtotal) if cart_lines else Decimal("0.00")
    return {"subtotal": subtotal, "shipping": fee, "total": subtotal + fee,
            "has_issues": any(l.issue for l in cart_lines)}
