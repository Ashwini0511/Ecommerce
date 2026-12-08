from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..forms import CheckoutForm
from ..models import Order
from ..security import is_safe_redirect
from ..services import cart as cart_service
from ..services import orders as order_service
from ..services.mail import send_mail

bp = Blueprint("cart", __name__)


@bp.route("/cart")
def view():
    lines = cart_service.lines()
    return render_template("shop/cart.html", lines=lines, totals=cart_service.totals(lines))


@bp.route("/cart/add", methods=["POST"])
def add():
    variant_id = request.form.get("variant_id", type=int)
    qty = request.form.get("qty", 1, type=int) or 1
    ok, message = cart_service.add(variant_id, qty) if variant_id else (False, "Choose an option first.")
    flash(message, "success" if ok else "danger")
    if ok and request.form.get("buy_now"):
        return redirect(url_for("cart.checkout"))
    if ok:
        return redirect(url_for("cart.view"))
    nxt = request.form.get("next")
    return redirect(nxt if is_safe_redirect(nxt) else url_for("main.shop"))


@bp.route("/cart/update", methods=["POST"])
def update():
    variant_id = request.form.get("variant_id", type=int)
    qty = request.form.get("qty", type=int)
    if variant_id is not None and qty is not None:
        cart_service.set_qty(variant_id, qty)
    return redirect(url_for("cart.view"))


@bp.route("/cart/remove", methods=["POST"])
def remove():
    variant_id = request.form.get("variant_id", type=int)
    if variant_id is not None:
        cart_service.remove(variant_id)
        flash("Item removed from your cart.", "info")
    return redirect(url_for("cart.view"))


@bp.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    lines = cart_service.lines()
    if not lines:
        flash("Your cart is empty.", "info")
        return redirect(url_for("cart.view"))
    totals = cart_service.totals(lines)
    if totals["has_issues"]:
        flash("Some items in your cart need attention before you can check out.", "danger")
        return redirect(url_for("cart.view"))
    if not current_user.addresses:
        flash("Add a delivery address to continue.", "info")
        return redirect(url_for("account.address_new", next=url_for("cart.checkout")))

    form = CheckoutForm()
    if request.method == "GET":
        default = next((a for a in current_user.addresses if a.is_default), current_user.addresses[0])
        form.address_id.data = default.id
    if form.validate_on_submit():
        address = next((a for a in current_user.addresses if a.id == form.address_id.data), None)
        if address is None:
            flash("Please choose one of your saved addresses.", "danger")
        else:
            try:
                order = order_service.place_order(current_user, address, lines, note=form.note.data)
            except order_service.OrderError as exc:
                flash(str(exc), "danger")
                return redirect(url_for("cart.view"))
            cart_service.clear()
            _notify(order)
            return redirect(url_for("cart.confirmation", number=order.order_number))
    return render_template("shop/checkout.html", form=form, lines=lines, totals=totals,
                           addresses=current_user.addresses)


def _notify(order):
    """Order confirmation to the customer and a new-order notice to each seller (best effort)."""
    summary = "\n".join(f"  {i.quantity} × {i.product_name} ({i.variant_title}) — ₹{i.line_total}" for i in order.items)
    send_mail(order.customer.email, f"Order {order.order_number} confirmed",
              f"Hi {order.customer.name},\n\nThanks for your order!\n\n{summary}\n\nTotal: ₹{order.total}\n"
              f"Payment: cash on delivery\nShip to: {order.ship_address_one_line()}\n")
    by_seller = {}
    for item in order.items:
        by_seller.setdefault(item.seller, []).append(item)
    for seller, items in by_seller.items():
        body = "\n".join(f"  {i.quantity} × {i.product_name} ({i.variant_title}) SKU {i.sku}" for i in items)
        send_mail(seller.user.email, f"New order {order.order_number}",
                  f"You have a new order from {order.ship_name}:\n\n{body}\n\n"
                  f"Open your seller dashboard to confirm and ship it.")


@bp.route("/order/<number>/confirmation")
@login_required
def confirmation(number):
    order = Order.query.filter_by(order_number=number, customer_id=current_user.id).first_or_404()
    return render_template("shop/confirmation.html", order=order)
