# Mitti Marketplace — multi-vendor pottery marketplace (Flask + MySQL)

Flask 3 app factory, Flask-SQLAlchemy, Flask-Migrate, Flask-Login, Flask-WTF. Database: **MySQL only** (SQLite is used solely by the test suite).
Roles: Super Admin, Seller (approval required), Customer. Products need admin approval before they are public.

## Local setup
1. Create the database and user: run `scripts/create_mysql_db.sql` as a MySQL admin (edit the password first).
2. `python -m venv .venv && .venv\Scripts\activate && pip install -r requirements.txt`
3. `copy .env.example .env` and set `SECRET_KEY` and `DATABASE_URL`.
4. `flask --app app db upgrade`
5. `flask --app app create-admin` (prompts for credentials)
6. Optional demo data (development only): `flask --app app seed-demo --password "<choose one>"`
7. `flask --app app run`

## Tests
`pip install -r requirements-dev.txt && pytest`

## Status
Done: catalogue (categories, variants, attributes, search/filters), cart, COD checkout, orders + per-seller fulfilment, seller and admin dashboards, approvals, uploads, email (console backend), CSRF, rate limits.
Not yet: Razorpay payments, reviews, commissions/earnings, refunds, SES email, Docker/Nginx deployment files. See IMPLEMENTATION_PLAN.md.
