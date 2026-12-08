import re
import unicodedata


def slugify(value: str, max_length=100) -> str:
    value = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return value[:max_length].strip("-") or "item"


def unique_slug(model, base: str, column="slug", exclude_id=None, max_length=100) -> str:
    """Return `base`, `base-2`, `base-3`… not yet used in model.column."""
    base = slugify(base, max_length - 6)
    if base.isdigit():  # keep numeric-only slugs from colliding with legacy /product/<id> URLs
        base = f"item-{base}"
    col = getattr(model, column)
    candidate, n = base, 1
    while True:
        query = model.query.filter(col == candidate)
        if exclude_id is not None:
            query = query.filter(model.id != exclude_id)
        if not query.first():
            return candidate
        n += 1
        candidate = f"{base}-{n}"


def like_escape(term: str) -> str:
    """Escape LIKE wildcards in user input (use with escape='\\')."""
    return term.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
