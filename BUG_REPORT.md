# BUG_REPORT.md

Severity: **C**ritical · **H**igh · **M**edium · **L**ow. Secret values are intentionally not reproduced; only their location is given.
Line numbers refer to the current files (CRLF line endings).

## A. Security

| ID | Sev | File | Issue | Recommended fix |
|---|---|---|---|---|
| SEC-01 | C | `routes.py:69`, `:91` | Passwords stored and compared in **plaintext**; login does `filter_by(email, password)`. | `werkzeug.security.generate_password_hash` / `check_password_hash` (or Flask-Bcrypt/argon2); look up by email then verify; add a migration that forces reset for existing rows. |
| SEC-02 | C | `routes.py:118,126,155` | `/admin`, `/add_product`, `/delete_product/<id>` have **no authentication or authorisation**; anyone can add/delete any product. | Add `role` to `User`; protect with a `login_required` + role decorator (Flask-Login is already a dependency); enforce seller ownership on edit/delete. |
| SEC-03 | C | `db.py:10`, `routes.py:11`, `config.py:2` | Hard-coded `SECRET_KEY` literals (three different values). Anyone who reads the repo can forge session cookies (→ impersonate any `user_id`). Already in git history. | Load from env (`SECRET_KEY`), fail to start if missing in production; **treat the committed keys as compromised and rotate**. |
| SEC-04 | C | `db.py:11` | Hard-coded **MySQL root** username/password in source/git history. | Move to `DATABASE_URL` env var; create a least-privilege DB user; rotate the root password (it is in git history). |
| SEC-05 | H | all POST forms | **No CSRF protection** (Flask-WTF listed but unused). Includes login, signup, add/delete product. | `CSRFProtect(app)` + `{{ csrf_token() }}` hidden field in every form; make `/logout` POST. |
| SEC-06 | H | `routes.py:136-138` | File upload: no extension/MIME whitelist, no size limit, no content check, original filename reused (overwrite/collision), saved under `static/` (served directly; an uploaded `.html`/`.svg` = stored XSS). | Whitelist `png/jpg/webp`, verify with Pillow, `MAX_CONTENT_LENGTH`, random UUID filenames, store outside `static` or on S3. |
| SEC-07 | H | `routes.py:77`, `:202` | `flash(f"Error: {str(e)}")` leaks DB/driver internals to users. | Log exception server-side; flash a generic message. |
| SEC-08 | H | `config.py:4` | `DEBUG = True` hard-coded; `run.py:5` `debug=True`. Werkzeug debugger = remote code execution if exposed. | `DEBUG` from env, default False; never run `run.py` in production. |
| SEC-09 | M | `routes.py:64`, `:183` | Account/e-mail enumeration via distinct messages; no rate-limiting or lockout on login. | Generic messages; Flask-Limiter on `/sign`, `/signup`. |
| SEC-10 | M | `app.py` | No session-cookie hardening (`SESSION_COOKIE_SECURE`, `SAMESITE`, lifetime) and no security headers (CSP, HSTS, X-Frame-Options). | Set config + Flask-Talisman (or nginx headers). |
| SEC-11 | M | `signup` | No password policy / email validation. | WTForms validators (`Email`, `Length(min=8)`), server-side. |
| SEC-12 | M | `base.html:8`, `shop.html:7`, `index.html:8` | CDN CSS without SRI; two different Font Awesome versions. | Pin one version + `integrity`/`crossorigin`, or self-host. |
| SEC-13 | L | `/register_seller` | GST/phone not validated; any visitor can register unlimited sellers. | Format validation (GSTIN regex), tie to authenticated user, add approval status. |
| SEC-14 | — | — | **Good:** ORM everywhere (no raw SQL → no SQL injection found); Jinja autoescape on and no `|safe` usage found. | Keep. |

## B. Functional bugs

| ID | Sev | File | Issue | Fix |
|---|---|---|---|---|
| BUG-01 | H | `run.py`, `manage.py` | Both import `app` from legacy **`db.py`**, not `app.py`. Running them serves stubbed routes (`/admin` → text "admin", `/delete_product` GET stub). | Decide canonical app (see PROJECT_AUDIT §8) and point entry points at it. |
| BUG-02 | H | `db.py:177` | `render_template('sign up')` → `TemplateNotFound` (500) on `/signup`. | Legacy file; remove after consolidation. |
| BUG-03 | H | `routes.py:137` / repo | `static/Uploads` does not exist and relative path depends on CWD → first product upload raises `FileNotFoundError`. | `os.makedirs(..., exist_ok=True)` at startup; absolute path from `app.root_path` or `UPLOAD_FOLDER` env. |
| BUG-04 | H | `models.py` vs `db.py` vs migration | Three divergent schemas: `models.py` Product has no `seller_id/is_approved`, table `product`; `db.py` uses `products`; migration drops `product`. The active app cannot be upgraded with the existing migration. | Single source of truth in `models.py`; regenerate a baseline migration. |
| BUG-05 | H | `sign.html:16-17`, `signin.css` | Form has a "username" field that backend ignores and `type="username"` is invalid; labels point to wrong ids; flash messages not rendered → users never see "Invalid email or password". | Remove username field; add flash block (or move to shared base template). |
| BUG-06 | H | `routes.py` | No `/forgotpassword` route though linked (`sign.html:25`); template form posts to `/templates/forgotpassword.html`. | Implement token-based reset (itsdangerous) + mail, or hide the link until built. |
| BUG-07 | M | `index.html:44-45,181,215-233`, `base.html:34-35,171` | Hard-coded `/templates/*.html` URLs → 404. | `url_for('shop')`, `url_for('seller')`, etc. |
| BUG-08 | M | `productpage.html:9`, `shop.html:98` | `url_for('static', filename=product.image)` with empty image; fallback path `Assets/default.png` doesn't exist (folder is `Assests`). | Add default image, fix folder spelling (or path), guard in template. |
| BUG-09 | M | `shop.html` | Filter checkboxes are decorative; references `product.is_new`, `product.review_count` which are not model attributes. | Implement `/shop?category=&min=&max=` filtering or remove; add fields if wanted. |
| BUG-10 | M | `routes.py:128-129` | `request.form['productName']` / `float(...)` raise 400/500 on missing/invalid input. | Validate with WTForms; `Decimal` parsing; friendly errors. |
| BUG-11 | M | `routes.py:21,29` | Public pages list **all** products (approval concept absent). | Add `is_approved` + filter once approval flow is ported. |
| BUG-12 | M | `index.js:1-6` | Throws `TypeError` if `.hamburger` isn't on the page. | Null-check before `addEventListener`. |
| BUG-13 | M | `routes.py:73-78` | Duplicate **username** not pre-checked (unique constraint) → raw exception flashed. | Check or catch `IntegrityError` and show specific message. |
| BUG-14 | L | `routes.py:37,121,157` | `Query.get_or_404` is legacy API in SQLAlchemy 2.x (deprecation warnings). | `db.get_or_404(Model, id)`. |
| BUG-15 | L | `templates/migrations/` | Stray duplicate of `migrations/` inside `templates/`. | Delete after confirmation (not done in this audit). |
| BUG-16 | L | `admin.html`, `sign.html`, `signup.html`, `forgotpassword.html` | Hard-coded `/static/...` and form `action` paths instead of `url_for`; breaks under a URL prefix; header says "Seller Dashboard" while nav says "Admin Login". | Use `url_for`. |
| BUG-17 | L | `db.py:~100-125` | (legacy) `seller_id` assigned inside the `if image_file` block → `UnboundLocalError` when no image; `/sign` creates a user and "logs in" without any check; no prefix check on duplicates. | Moot if legacy removed; port logic carefully. |

## C. Dependency / environment

| ID | Sev | File | Issue | Fix |
|---|---|---|---|---|
| DEP-01 | M | `requirements.txt` | File is **UTF-16 LE with BOM**; pip copes, but Dependabot, `pip-audit`, Docker tooling and many CI tools do not. | Re-save as UTF-8. |
| DEP-02 | H | `requirements.txt` | Missing runtime deps: `PyMySQL` (used by `db.py`), `cryptography` (MySQL 8 auth), `gunicorn`, `python-dotenv`, and `Flask-Mail`/`Pillow` if adopted. Flask-Login/Flask-WTF/WTForms listed but unused. | Split `requirements.txt` (runtime) and `requirements-dev.txt`; pin. |
| DEP-03 | M | environment | Local env has Flask 3.0.3 / Werkzeug 3.0.3 / Flask-Migrate 4.0.7, but file pins 3.1.2 / 3.1.3 / 4.1.0 → "works on my machine" drift. | Recreate venv from the pinned file. |
| DEP-04 | — | — | **Not verified:** CVE status of pinned versions (no network scan performed). | Run `pip-audit -r requirements.txt` as the first implementation step. |

## D. Performance

| ID | Sev | Issue | Fix |
|---|---|---|---|
| PERF-01 | M | `/shop` runs `Product.query.all()` – unbounded; no pagination. | `paginate()`, 12–24/page. |
| PERF-02 | M | No indexes on `Product.category`, `is_approved`, `seller_id`, `created_at`. | Add indexes in migration when filtering lands. |
| PERF-03 | L | Full-size uploaded images served directly; large jpegs in `static/Assests`. | Generate thumbnails/WebP; nginx caching headers. |
| PERF-04 | L | Float money type. | `Numeric(10,2)`. |
