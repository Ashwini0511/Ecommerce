# PROJECT_ROADMAP.md

Proposed plan. **Nothing here has been started.** It assumes: keep Flask + SQLAlchemy + Jinja, make `app.py`/`routes.py`/`models.py` the canonical app, MySQL in production. Phases 0–1 depend on your answers to the questions in PROJECT_AUDIT §8. No existing feature is deleted; legacy `db.py` is only retired after its unique logic (seller link, approval flow) is ported and you confirm.

Effort estimates are rough single-developer days.

## Phase 0 – Safety net (≈1 day)
- Recreate venv from pinned requirements; re-save `requirements.txt` as UTF-8; add missing deps (PyMySQL, cryptography, gunicorn, python-dotenv); run `pip-audit`.
- Rotate and remove all hard-coded secrets (SEC-03/04), add `.env.example`, fix `.gitignore` (`.env`, `static/Uploads/`).
- Add pytest skeleton and a smoke test per existing route (characterisation tests before any refactor).

## Phase 1 – Consolidate architecture (≈2–3 days)
- Introduce `create_app()` + env-based config classes + `wsgi.py`; move routes into Blueprints (`main`, `auth`, `seller`, `admin`) without changing URLs.
- Single schema in `models.py`: add `Product.seller_id`, `is_approved`, timestamps, `Numeric` price; `User.role`; `Seller.user_id`, status.
- Wire Flask-Migrate; remove `create_all()`; generate one clean baseline migration (+ data-preserving script if you have existing MySQL data).
- Port approval routes from `db.py` into admin blueprint + create the missing `pending_products.html`; retire `db.py`, `run.py`/`manage.py` repointed; delete stray `templates/migrations/` (on approval).
- Shared `base.html` actually extended by all pages; flash-message partial; custom 404/500.

## Phase 2 – Security & correctness (≈3–4 days)
- Password hashing + forced reset for existing users; Flask-Login sessions; role decorators; seller ownership checks.
- CSRF everywhere; POST logout; WTForms validation for all forms; generic error messages + server-side logging.
- Hardened uploads (whitelist, Pillow verify, UUID names, size cap, absolute upload dir auto-created).
- Rate-limiting, cookie flags, security headers.
- Fix BUG-05…BUG-16 (dead links, image fallbacks, sign-in form, forgot-password flow).

## Phase 3 – Complete the storefront (scope pending your decision, ≈2–3 weeks)
1. Shop: server-side filtering, search, sort, pagination (only approved products).
2. Seller dashboard: own products CRUD, edit page, status badges.
3. Cart (session or DB) → Checkout → `Order`/`OrderItem`, address, order history.
4. Payments (gateway TBD), stock decrement, order e-mails.
5. Contact form persistence/e-mail; static pages (About, FAQ, Privacy, Shipping, Returns).
6. Admin: users, sellers, orders, product moderation.
7. Reviews/ratings, wishlist (optional).

## Phase 4 – Production deployment on AWS EC2 (≈2–3 days)
- Provision per PRODUCTION_READINESS blueprint: EC2 + RDS MySQL, nginx, Gunicorn/systemd, certbot HTTPS, env-file secrets.
- Logging, `/healthz`, CloudWatch alarms, DB backup + restore drill, uploads to S3 (optional).
- CI (GitHub Actions: ruff, pytest, pip-audit) and scripted release.

## Phase 5 – Hardening & polish (ongoing)
- Load test `/shop`; add indexes; image thumbnails/CDN; caching.
- Accessibility/SEO pass; README rewritten to match reality (setup, run, deploy).

## Suggested order of first PRs (smallest risk first)
1. Phase 0 (no behaviour change)
2. Phase 1 factory/blueprints/schema (behaviour-preserving)
3. Phase 2 security fixes
4. Phase 4 deployment of the now-secure MVP (so you have a real environment early)
5. Phase 3 features incrementally, each deployable

## Open decisions (blockers)
See PROJECT_AUDIT.md §8: canonical app, roles model, commerce scope/payment gateway/currency, MySQL hosting & existing data, domain/AWS details, e-mail provider.
