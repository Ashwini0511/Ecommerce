# Phase 1 report – architecture (behaviour-preserving refactor)

## New structure
```
marketplace/            application package
  __init__.py           create_app(config_name, overrides) – factory
  config.py             env-driven config + validation (production fails fast)
  extensions.py         db, migrate, csrf
  models.py             User, Product, Seller (schema UNCHANGED)
  errors.py  logging_config.py  cli.py
  blueprints/           main · auth · admin · seller
app.py / wsgi.py        `app = create_app()`  (gunicorn app:app | wsgi:app)
run.py / manage.py      dev server / Flask CLI, both now use the factory
models.py, config.py    thin compatibility shims (legacy files still import them)
templates/base.html     shared layout; templates/partials/{flash,csrf}.html; templates/errors/error.html
```
`templates/` and `static/` stay at the project root (no file moves). Legacy `db.py` and `routes.py` are **untouched and no longer used**; kept until you approve removal (db.py still holds the approval flow to be ported in Phase 7).

## URLs
All existing paths unchanged (`/`, `/shop`, `/product/<id>`, `/contact`, `/signup`, `/sign`, `/logout`, `/admin`, `/add_product`, `/delete_product/<id>`, `/seller`, `/register_seller`). Endpoint names are now blueprint-qualified (`main.shop`, `auth.sign`, `admin.dashboard`, `seller.landing`, …); all templates updated. New: `GET /healthz` (JSON, 503 when DB down).

## What changed
| Area | Change |
|---|---|
| Config | `APP_ENV` development/testing/production. Production **refuses to start** without a strong `SECRET_KEY` (≥32 chars, not a placeholder) and `DATABASE_URL`, and with `DEBUG` on. Dev without a key uses an ephemeral random key (warning). Cookies: HttpOnly, SameSite=Lax, Secure in production. `MAX_UPLOAD_MB` (default 5). No secrets in source (SEC-03/04 code side). |
| Factory | no import-time side effects except in `app.py`; `AUTO_CREATE_TABLES` (dev default true, prod false); `flask init-db` (blocked in production); Flask-Migrate wired; optional `ProxyFix` (`TRUST_PROXY`). |
| CSRF | Flask-WTF `CSRFProtect` on every form (all 9 POST forms carry the token); failures → 400 page (SEC-05). |
| Errors/logging | Branded 400/403/404/405/413/500 pages; unhandled errors logged with traceback and DB rollback, user sees a generic message; stdout logging + optional rotating file; leaked `Error: <exception>` flashes replaced by generic messages (SEC-07). |
| Headers | `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`; HSTS in production over HTTPS. CSP deferred (inline handlers/CDN need a Phase 11 pass). |
| Templates | One `base.html` (header/footer/flash/blocks) extended by **all** pages; flash messages now visible everywhere (BUG-05 partly); dead `/templates/*.html` links fixed (BUG-07); font-awesome unified to one pinned version with SRI (SEC-12); `index.js` null-guard (BUG-12). |
| Small fixes | upload folder auto-created (BUG-03), `db.get_or_404` instead of legacy `Query.get_or_404` (BUG-14). |

## Deliberately NOT changed (later phases)
Plaintext passwords and unauthenticated `/admin`, `/add_product`, `/delete_product` (Phase 3); no input/upload validation (`float()` crash on bad price, any file type) (Phase 2/7); sign-in form still has the useless "username" field; `/forgotpassword` still missing; schema/migrations (Phase 2).
The 10 `known_issue` characterisation tests still pass, i.e. these behaviours are intentionally identical.

## Verification
- `64 passed` (28 behaviour-preservation tests from Phase 0 now run against the new factory + 36 new tests: config validation, endpoints/URLs, health, headers, error pages, 413, CSRF enforced/accepted on every form, flash visibility, no exception leakage).
- Manual HTTP smoke test against a real dev server (temp DB): all pages 200, POST without token 400, signup → login (welcome flash shown) → upload product → listed on /shop → product page → delete, all with real CSRF tokens.
- `APP_ENV=production` with missing/weak secret fails at startup; `init-db` refused in production; `manage.py routes` works.
- **Not verified:** visual rendering in a browser (no browser available here). Expected differences to eyeball: the home page now shows the heart/cart/user icons in its header (as shop/contact already did); contact page footer now uses the common footer (with link columns); icons use Font Awesome 6.7.2 everywhere (home used 6.4.0 – `fa-watch-smart` in the category strip was never a valid icon). Please click through `/`, `/shop`, `/contact`, `/sign`, `/signup`, `/seller`, `/admin`.

## Cautions
- **Do not run `python manage.py db upgrade`** / `flask db upgrade`: the only existing revision (`d4672cd27a8e`) drops table `product`. Phase 2 replaces this with a reconciled baseline.
- Uploaded images must live under `static/` (they are stored as `Uploads/<file>` and served by `/static`); the app warns if `UPLOAD_FOLDER` is elsewhere. The storage service (Phase 7) removes this coupling.
- Set `SECRET_KEY` in `.env` (copy `.env.example`) so dev sessions survive restarts.

## Next
Phase 2 (schema expand + migrations) needs your DB discovery output (docs/DB_BACKUP_AND_DISCOVERY.md), a backup + restore test, and approval before any migration touches real data.
