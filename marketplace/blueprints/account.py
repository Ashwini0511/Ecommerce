from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from ..forms import AddressForm, ChangePasswordForm, ProfileForm
from ..models import Address, Order
from ..security import is_safe_redirect
from ..services import orders as order_service

bp = Blueprint("account", __name__, url_prefix="/account")


@bp.before_request
@login_required
def _require_login():
    pass


@bp.route("/")
def overview():
    recent = (Order.query.filter_by(customer_id=current_user.id).order_by(Order.created_at.desc()).limit(3).all())
    return render_template("account/overview.html", recent=recent)


@bp.route("/orders")
def orders():
    page = db.paginate(db.select(Order).where(Order.customer_id == current_user.id)
                       .order_by(Order.created_at.desc()), page=request.args.get("page", 1, type=int),
                       per_page=10, error_out=False)
    return render_template("account/orders.html", page=page)


def _own_order(number):
    return Order.query.filter_by(order_number=number, customer_id=current_user.id).first_or_404()


@bp.route("/orders/<number>")
def order_detail(number):
    return render_template("account/order_detail.html", order=_own_order(number))


@bp.route("/orders/<number>/cancel", methods=["POST"])
def cancel_order(number):
    order = _own_order(number)
    try:
        order_service.cancel_order(order, current_user.id)
        flash("Your order has been cancelled.", "success")
    except order_service.OrderError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("account.order_detail", number=number))


# ---- addresses --------------------------------------------------------------------------------
@bp.route("/addresses")
def addresses():
    return render_template("account/addresses.html", addresses=current_user.addresses)


@bp.route("/addresses/new", methods=["GET", "POST"])
def address_new():
    form = AddressForm()
    if request.method == "GET":
        form.full_name.data, form.phone.data = current_user.name, current_user.phone
    if form.validate_on_submit():
        is_first = not current_user.addresses
        address = Address()
        form.populate_obj(address)
        address.user_id = current_user.id
        if form.is_default.data or is_first:
            for a in current_user.addresses:
                a.is_default = False
            address.is_default = True
        db.session.add(address)
        db.session.commit()
        flash("Address saved.", "success")
        nxt = request.args.get("next")
        return redirect(nxt if is_safe_redirect(nxt) else url_for("account.addresses"))
    return render_template("account/address_form.html", form=form, title="Add a delivery address")


def _own_address(address_id):
    return Address.query.filter_by(id=address_id, user_id=current_user.id).first_or_404()


@bp.route("/addresses/<int:address_id>/edit", methods=["GET", "POST"])
def address_edit(address_id):
    address = _own_address(address_id)
    form = AddressForm(obj=address)
    if form.validate_on_submit():
        if form.is_default.data:
            for a in current_user.addresses:
                a.is_default = False
        form.populate_obj(address)
        db.session.commit()
        flash("Address updated.", "success")
        return redirect(url_for("account.addresses"))
    return render_template("account/address_form.html", form=form, title="Edit address")


@bp.route("/addresses/<int:address_id>/delete", methods=["POST"])
def address_delete(address_id):
    address = _own_address(address_id)
    was_default = address.is_default
    db.session.delete(address)
    db.session.commit()
    if was_default:
        nxt = Address.query.filter_by(user_id=current_user.id).first()
        if nxt:
            nxt.is_default = True
            db.session.commit()
    flash("Address removed.", "success")
    return redirect(url_for("account.addresses"))


# ---- profile ----------------------------------------------------------------------------------
@bp.route("/profile", methods=["GET", "POST"])
def profile():
    profile_form = ProfileForm(obj=current_user, prefix="p")
    pw_form = ChangePasswordForm(prefix="c")
    if "p-name" in request.form and profile_form.validate_on_submit():
        current_user.name, current_user.phone = profile_form.name.data, profile_form.phone.data or None
        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("account.profile"))
    if "c-current" in request.form and pw_form.validate_on_submit():
        if not check_password_hash(current_user.password_hash, pw_form.current.data):
            pw_form.current.errors.append("Current password is incorrect.")
        else:
            current_user.password_hash = generate_password_hash(pw_form.password.data)
            db.session.commit()
            flash("Password changed.", "success")
            return redirect(url_for("account.profile"))
    return render_template("account/profile.html", profile_form=profile_form, pw_form=pw_form)
