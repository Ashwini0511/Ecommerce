"""Jinja filters, globals and context processors."""
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from flask import current_app, session, url_for

from .models import Category

STATUS_LABELS = {
    "placed": "Order placed", "confirmed": "Confirmed", "packed": "Packed", "shipped": "Shipped",
    "delivered": "Delivered", "cancelled": "Cancelled", "partially_shipped": "Partly shipped",
    "pending": "Pending review", "approved": "Approved", "rejected": "Rejected", "draft": "Draft",
    "archived": "Archived", "suspended": "Suspended",
}
STATUS_TONES = {
    "approved": "success", "delivered": "success", "shipped": "info", "partially_shipped": "info",
    "confirmed": "info", "packed": "info", "placed": "warning", "pending": "warning", "draft": "muted",
    "rejected": "danger", "cancelled": "danger", "suspended": "danger", "archived": "muted",
}


def inr(value, decimals=None):
    """Format as Indian rupees with lakh/crore grouping: 123456.5 -> ₹1,23,456.50 (no decimals when whole)."""
    if value is None or value == "":
        return ""
    d = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    whole, frac = divmod(abs(d), 1)
    digits = str(int(whole))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join(groups + [tail])
    show_decimals = (frac != 0) if decimals is None else bool(decimals)
    out = "₹" + digits + (f".{int(frac * 100):02d}" if show_decimals else "")
    return "-" + out if d < 0 else out


def img_url(path):
    return url_for("static", filename=path or "img/placeholder.svg")


def register_templating(app):
    app.jinja_env.filters["inr"] = inr
    app.jinja_env.filters["status_label"] = lambda s: STATUS_LABELS.get(s, (s or "").replace("_", " ").capitalize())
    app.jinja_env.filters["status_tone"] = lambda s: STATUS_TONES.get(s, "muted")
    app.jinja_env.filters["dt"] = lambda v, fmt="%d %b %Y": v.strftime(fmt) if v else ""
    app.jinja_env.globals["img_url"] = img_url

    @app.context_processor
    def inject_globals():
        from .services import cart
        try:
            nav_categories = (Category.query.filter_by(parent_id=None, is_active=True)
                              .order_by(Category.sort_order, Category.name).all())
        except Exception:  # DB not migrated yet (e.g. first boot): still render error pages
            current_app.logger.warning("Could not load navigation categories", exc_info=True)
            nav_categories = []
        return {
            "site_name": current_app.config["SITE_NAME"],
            "nav_categories": nav_categories,
            "cart_count": cart.count() if session else 0,
            "current_year": datetime.utcnow().year,
        }
