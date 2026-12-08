from datetime import datetime

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db, limiter
from ..forms import (ForgotPasswordForm, LoginForm, RegisterForm, ResetPasswordForm, SellerRegisterForm)
from ..models import ROLE_ADMIN, ROLE_CUSTOMER, ROLE_SELLER, SellerProfile, User
from ..security import is_safe_redirect
from ..services.mail import send_mail
from ..services.tokens import make_reset_token, user_from_reset_token

bp = Blueprint("auth", __name__)

# Verified against when the email is unknown so response time doesn't reveal which emails exist.
_DUMMY_HASH = generate_password_hash("not-a-real-password")


def _home_for(user):
    if user.role == ROLE_ADMIN:
        return url_for("admin.dashboard")
    if user.role == ROLE_SELLER:
        return url_for("seller.dashboard")
    return url_for("main.home")


def _sign_in(user, remember=False):
    session.pop("cart_owner", None)
    login_user(user, remember=remember)
    session.permanent = True
    user.last_login_at = datetime.utcnow()
    db.session.commit()


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute; 50 per hour", methods=["POST"])
def login():
    if current_user.is_authenticated:
        return redirect(_home_for(current_user))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower()).first()
        ok = check_password_hash(user.password_hash if user else _DUMMY_HASH, form.password.data)
        if user and ok and user.is_active:
            _sign_in(user, remember=form.remember.data)
            flash(f"Welcome back, {user.name.split()[0]}!", "success")
            nxt = request.args.get("next")
            return redirect(nxt if is_safe_redirect(nxt) else _home_for(user))
        flash("Incorrect email or password." if not (user and ok) else "This account has been disabled.", "danger")
    return render_template("auth/login.html", form=form)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("main.home"))


@bp.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per hour", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(_home_for(current_user))
    form = RegisterForm()
    if form.validate_on_submit():
        email = form.email.data.lower()
        if User.query.filter_by(email=email).first():
            form.email.errors.append("An account with this email already exists. Try signing in.")
        else:
            user = User(name=form.name.data, email=email, phone=form.phone.data or None, role=ROLE_CUSTOMER,
                        password_hash=generate_password_hash(form.password.data))
            db.session.add(user)
            db.session.commit()
            _sign_in(user)
            flash("Your account is ready. Happy shopping!", "success")
            nxt = request.args.get("next")
            return redirect(nxt if is_safe_redirect(nxt) else url_for("main.home"))
    return render_template("auth/register.html", form=form)


@bp.route("/become-a-seller", methods=["GET", "POST"])
@limiter.limit("5 per hour", methods=["POST"])
def register_seller():
    if current_user.is_authenticated:
        flash("Sign out first to register a separate seller account.", "info")
        return redirect(_home_for(current_user))
    form = SellerRegisterForm()
    if form.validate_on_submit():
        email = form.email.data.lower()
        if User.query.filter_by(email=email).first():
            form.email.errors.append("An account with this email already exists.")
        elif form.gst.data and SellerProfile.query.filter_by(gst=form.gst.data.upper()).first():
            form.gst.errors.append("This GSTIN is already registered.")
        else:
            user = User(name=form.name.data, email=email, phone=form.phone.data, role=ROLE_SELLER,
                        password_hash=generate_password_hash(form.password.data))
            user.seller_profile = SellerProfile(
                store_name=form.store_name.data, owner_name=form.name.data, phone=form.phone.data,
                gst=(form.gst.data.upper() or None), city=form.city.data, state=form.state.data,
                description=form.description.data or None)
            db.session.add(user)
            db.session.commit()
            send_mail(current_app.config["SUPPORT_EMAIL"], f"New seller registration: {form.store_name.data}",
                      f"{form.name.data} <{email}> registered the store '{form.store_name.data}' "
                      f"and is waiting for approval.")
            _sign_in(user)
            flash("Thanks for registering! Your store is pending approval — we'll email you once it's reviewed.",
                  "success")
            return redirect(url_for("seller.dashboard"))
    return render_template("auth/register_seller.html", form=form)


@bp.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per hour", methods=["POST"])
def forgot_password():
    form = ForgotPasswordForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower()).first()
        if user and user.is_active:
            link = url_for("auth.reset_password", token=make_reset_token(user), _external=True)
            send_mail(user.email, "Reset your password",
                      f"Hi {user.name},\n\nUse this link to choose a new password (valid for 1 hour):\n{link}\n\n"
                      "If you didn't request this, you can ignore this email.")
        flash("If an account exists for that email, we've sent a link to reset the password.", "info")
        return redirect(url_for("auth.login"))
    return render_template("auth/forgot_password.html", form=form)


@bp.route("/reset-password/<token>", methods=["GET", "POST"])
@limiter.limit("10 per hour", methods=["POST"])
def reset_password(token):
    user = user_from_reset_token(token)
    if user is None:
        flash("That reset link is invalid or has expired. Please request a new one.", "danger")
        return redirect(url_for("auth.forgot_password"))
    form = ResetPasswordForm()
    if form.validate_on_submit():
        user.password_hash = generate_password_hash(form.password.data)
        db.session.commit()
        flash("Password updated. You can now sign in.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/reset_password.html", form=form)
