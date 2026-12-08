# PROJECT_AUDIT.md

Audit date: 2026-12-08 · Scope: static review of the full repository (no source modified, application not executed, no network/vulnerability scan run).
Remote: `origin → github.com/Ashwini0511/Ecommerce` (branch `main`, 20+ "Add files via upload" commits, no tags/CI).

## 1. Executive summary

A small Flask storefront (~600 lines of Python, 8 templates, 8 CSS files, 1 JS file). **It is a front-end prototype with partial back-end plumbing**, not a working e-commerce system. The biggest structural problem is that the repo contains **two competing back-ends**:

| | `app.py` + `routes.py` + `models.py` + `config.py` | `db.py` (+ `run.py`, `manage.py`, `migrations/`) |
|---|---|---|
| Style | Class-based routes (`EcommerceRoutes`), models split out | Single monolithic file, models + routes mixed |
| DB | SQLite (`sqlite:///ecommerce.db`) | MySQL via PyMySQL, hard-coded root credentials |
| State | Mostly functional (browse, signup/login, add/delete product, seller register) | Half stubs (`/admin` returns the string "admin", `/signup` renders a non-existent template) but contains the only **seller→product link and admin approval flow** |
| Launched by | nothing (no WSGI entry point named; `app.run` is commented out) | `run.py`, `manage.py` (Flask-Migrate) |

`run.py`/`manage.py` start the *legacy stubbed* app, while the *better* app has no launcher. Migrations belong to the legacy app. This must be reconciled first (see Questions in section 8).

## 2. Repository structure

```
Ecommerce/
├─ app.py            Flask app object, db.create_all() at import, no factory
├─ config.py         Config class (hard-coded SECRET_KEY, SQLite, DEBUG=True)
├─ models.py         User, Product, Seller (no relationships, no seller_id/is_approved on Product)
├─ routes.py         EcommerceRoutes class – all routes registered in __init__
├─ db.py             LEGACY duplicate app: own models, routes, MySQL URI, secret key
├─ run.py / manage.py   import `app` from db.py (legacy)
├─ migrations/       Alembic (one revision; targets legacy MySQL schema)
├─ templates/        8 pages + a STRAY copy of migrations/ (templates/migrations/)
├─ static/CSS (8)  static/JS/index.js  static/Assests/ (sic, 6 jpegs)
├─ requirements.txt  UTF-16 LE encoded
└─ README.md         describes features that do not exist
```
Missing entirely: tests, WSGI entry point, `.env.example`, Dockerfile, CI, logging config, error pages, `static/Uploads/`.

## 3. Architecture

- **No application factory.** `app = Flask(...)` at module level, `db.create_all()` executes on import (`app.py:15-17`), which makes testing, migrations and multi-config impossible and creates tables as a side effect of importing.
- Routes defined inside a class `__init__` (`routes.py:15`): works, but is unconventional; Blueprints are the standard approach and README itself mentions them.
- Config is split across three places that disagree: `config.py` SECRET_KEY, `routes.py:11` overwrites it with another literal, `db.py:10` has a third.
- Flask-Migrate is imported only in the legacy `db.py`/`manage.py`; the "real" app (`app.py`) never calls `Migrate(app, db)`.
- Frontend: server-rendered Jinja2. Only `base.html` is a real base template, and **no page extends it** (`index.html`, `shop.html` each duplicate the whole header/footer). `base.html` also contains the full home-page body inside its `content` block.

## 4. Routes (active app: routes.py)

| Route | Methods | Notes |
|---|---|---|
| `/` | GET | first 4 products → `index.html` (template ignores `products`; shows hard-coded cards) |
| `/shop` | GET | all products, no pagination/filtering |
| `/product/<id>` | GET | detail page |
| `/contact` | GET | form posts to `#` – no handler |
| `/signup`, `/sign`, `/logout` | GET/POST | plaintext passwords, no CSRF |
| `/admin` | GET | **no auth** |
| `/add_product` | POST | **no auth**, no seller link |
| `/delete_product/<id>` | POST | **no auth** |
| `/seller`, `/register_seller` | GET / POST | seller form; not linked to a user |

Referenced but missing in the active app: `/forgotpassword` (linked from `sign.html:25`), `/success`, `/admin/products/pending`, `/admin/product/approve/<id>` (exist only in legacy `db.py`).

## 5. Data layer

- `models.py`: `User`, `Product`, `Seller` — no `Order`, `Cart`, `OrderItem`, `Review`, `Address`, `Payment`, `Contact` models.
- `Product` in `models.py` lacks `seller_id`, `is_approved`, timestamps, stock; the legacy `db.py` version has the first two. Table names differ (`product` vs `products`).
- The only migration (`d4672cd27a8e`) creates `products`, **drops `product`**, and alters `seller` columns using MySQL dialect types – it only makes sense against the author's existing local MySQL database and will not apply cleanly to an empty DB (FK to `seller.id` before any `seller` table is created in this history).
- `Float` used for prices (should be `Numeric(10,2)`).

## 6. Authentication & authorisation

- Session-based (`session['user_id']`); Flask-Login and Flask-WTF are in `requirements.txt` but **never imported**.
- Passwords stored and compared in **plaintext** (`routes.py:69`, `:91`).
- No roles (customer / seller / admin). "Admin Login" button just links to `/admin`.

## 7. Third-party / external

Font Awesome from cdnjs (two different versions, no SRI). No payment, email, storage, analytics or search integrations exist.

## 8. Clarifications needed before implementation (I will not assume these)

1. **Canonical back-end:** keep `app.py/routes.py` (recommended: it is cleaner and more complete) and port the seller-product-approval idea from `db.py`, then retire `db.py`? Or the reverse?
2. **Roles:** who is "admin" – platform owner who approves products, or the seller's own dashboard (the page is titled "Seller Dashboard")? Do sellers log in with a `User` account?
3. **Scope:** are cart, checkout, orders and payments in scope (README says yes; code has none)? If payments: which gateway? (GST field suggests India → Razorpay?) Currency `$` vs `₹`?
4. **Production DB:** MySQL on the same EC2, or RDS? Is existing data in the author's local MySQL something that must be preserved?
5. **Deployment:** domain name, AWS region, instance size, budget, and whether Docker is acceptable.
6. **Email:** provider for password-reset/contact mail (Flask-Mail is installed locally but is not in requirements).
