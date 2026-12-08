"""Role-based access control helpers."""
from functools import wraps
from urllib.parse import urljoin, urlparse

from flask import abort, flash, redirect, request, url_for
from flask_login import current_user

from .models import ROLE_ADMIN, ROLE_SELLER, SELLER_APPROVED


def roles_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


admin_required = roles_required(ROLE_ADMIN)
seller_required = roles_required(ROLE_SELLER)


def approved_seller_required(view):
    """Seller with an approved store profile (can manage products)."""
    @wraps(view)
    @seller_required
    def wrapped(*args, **kwargs):
        profile = current_user.seller_profile
        if profile is None or profile.status != SELLER_APPROVED:
            flash("Your seller account is awaiting approval. You can manage products once it is approved.", "info")
            return redirect(url_for("seller.dashboard"))
        return view(*args, **kwargs)
    return wrapped


def is_safe_redirect(target):
    """Only allow same-host relative redirects (prevents open redirects via ?next=)."""
    if not target:
        return False
    ref, test = urlparse(request.host_url), urlparse(urljoin(request.host_url, target))
    return test.scheme in ("http", "https") and ref.netloc == test.netloc and target.startswith("/")
