# IMPLEMENTATION_PLAN.md  (v2 – Pottery Marketplace)

Status: **DRAFT v2 – awaiting approval. No code, database or AWS changes have been made.**
Supersedes v1 (the "paintings / one-of-a-kind" assumption in v1 is withdrawn).
Inputs: audit reports, decisions of 2026-12-08, and the pottery-marketplace correction.

## 0. Business definition (as clarified)

A **multi-vendor pottery marketplace**: many sellers/artisans/businesses sell ceramic, terracotta, handmade and machine-made pottery and related home/garden/gift products. It is **not** a unique-artwork store: stock is normal quantities, products have variants, no artist-specific fields.

Roles: **Super Admin** (platform owner), **Seller**, **Customer** – RBAC, separate dashboards. Currency INR. Razorpay (gateway-agnostic interface). EC2 + Docker Compose + Nginx + Gunicorn, Amazon RDS MySQL (ap-south-1), SES email. Unchanged from v1 except where noted below.

## 1. How the existing (electronics) catalogue is implemented – findings

| Layer | Finding |
|---|---|
| Model (`models.py`) | `Product`: `name`, `category` (**free-text String(50)**), `price` (Float), `old_price`, `discount`, `rating` (int), `image` (one path), `description`. No seller, status, stock, SKU, variants, material, dimensions, timestamps. |
| Legacy model (`db.py`) | Adds `seller_id` FK and `is_approved` (default False); table named `products` (vs `product`); approval routes `/admin/products/pending`, `/admin/product/approve/<id>`. |
| Routes (`routes.py`) | `/` first 4 products, `/shop` all products, `/product/<id>`, admin add/delete. **Category is not used in any query** – no filtering exists. |
| Templates | Electronics is **hard-coded in HTML, not data-driven**: `index.html` and `base.html` have a fixed category strip (Electronics, Computers, Audio, Wearables, Cameras, Gaming with Font-Awesome icons) and four fixed "featured" cards (headphone, watch, camera, laptop jpegs from `static/Assests/`); `shop.html` has hard-coded filter checkboxes (electronics, audio, computers, wearables, photography, accessories; price bands in **$**). Product cards already read from DB, but with undefined attributes (`is_new`, `review_count`). |
| Assets | 6 stock electronics jpegs in `static/Assests/` (camera, headphone, laptop, mouse, smart phone, watch). |
| Data | **Unknown** – I cannot see your database. Any rows are electronics/demo products by inference. Needs your schema/dump (Q-DB). |

Conclusion: the *DB-backed* part of the catalogue is tiny and generic (name/price/description/image), so it can be **extended in place**; the electronics-specific part is **presentation hard-coding** that must be replaced by DB-driven categories. No existing route needs to be deleted.

## 2. Architecture (unchanged modular layout, catalogue added)

```
marketplace/   (package name; "app/" would collide with the app.py entry point)
  __init__.py  config.py  extensions.py
  models/        user seller catalog(category, attribute_term, product, variant, image)
                 inventory cart order payment commission review address misc
  blueprints/    main · auth · account · cart · seller · admin · payments
  services/      catalog · inventory · pricing · commission · orders · reviews · search
                 payments/(base, razorpay) · mail/(base, console, smtp-ses, outbox) · storage/(local, s3)
  security/      rbac, validators, upload checks
  templates/ static/ (shared base.html, ₹ filter, partials: product_card, filters, flash)
tests/ docs/ deploy/ wsgi.py app.py(compat) run.py manage.py
```
Existing `db.py` stays untouched until its logic is ported and tested (§12 compat table from v1 still applies).

## 3. Catalogue data model (new)

### 3.1 Category tree (admin-managed)
`category`: `id, parent_id (self-FK, nullable), name, slug (unique), description, image, sort_order, is_active, created_at`. Two levels supported (category → subcategory), deeper is possible without schema change. Public filter on a parent includes its descendants. Admin CRUD with safeguards: a category with products can be deactivated but **not deleted**.

Seed (editable by admin; proposed tree – see Q-CAT):
- Kitchen & Dining → Cups & Mugs · Plates & Bowls
- Vases & Planters
- Garden Pots
- Decorative Pottery
- Home Decor → Ceramic Lamps
- Pottery Gift Items
- Customised Pottery Products
- Ceramic Products · Terracotta Products · Handmade Pottery  *(see Q-CAT: top-level categories vs. material/type filters)*

A product has one **primary** category (leaf or parent) plus optional extra categories (`product_category` join) so e.g. a terracotta garden pot can appear in both lists.

### 3.2 Attribute lookups (admin-managed, drive filters)
`attribute_term`: `id, type (material | technique | colour | finish), name, slug, hex (colour only), sort_order, is_active`; unique `(type, slug)`.
Seed examples (editable): materials – ceramic, terracotta, clay, porcelain, stoneware, earthenware; techniques – wheel-thrown, hand-built/coiled, slip-cast, moulded, glazed, hand-painted; finishes – glossy, matte, unglazed, rustic, crackle; colours – common set with hex.
Why lookup tables, not free text: consistent filters ("Terracotta" ≠ "terracota"), seller dropdowns, admin control. Sellers may *request* a new term (admin approves) – optional.

### 3.3 Product (parent, listing-level)
`product`: `id, seller_id (FK), name, slug, description, primary_category_id, material_id, manufacturing_type (handmade | machine_made | mixed), technique_id (nullable), default dimensions (height_cm,width_cm,depth_cm, nullable), default weight_g (nullable), status (draft | pending | approved | rejected | archived), rejection_reason, reviewed_by, reviewed_at, is_available (seller on/off), is_customisable (bool), min_price / max_price (denormalised from variants for fast filter/sort), rating_avg, rating_count, created_at, updated_at, published_at`.
Existing columns `category`(text), `price`, `old_price`, `discount`, `rating`, `image`, `description`, and legacy `is_approved` are **kept** during transition (§6).
No artist/edition/provenance fields. Care/safety attributes (food-safe, microwave/dishwasher safe) are **not** added until you confirm (Q-CARE).

### 3.4 Variants (single source for SKU, price, stock)
Every product has **≥ 1 variant**. A "simple" product = one default variant, so cart/stock/order logic has a single code path.
`product_variant`: `id, product_id, sku (globally unique), title (e.g. "Large / Blue / Matte"), size_label, design_label, colour_id, finish_id, price (Numeric 10,2), compare_at_price (optional strike-through), stock_qty (int ≥ 0), low_stock_threshold, track_inventory (bool), height_cm, width_cm, depth_cm, weight_g (all nullable → inherit product defaults), is_active, sort_order, created_at, updated_at`.
Stock is a **quantity** (any integer ≥ 0; nothing assumes 1). A one-off item is simply a variant with stock 1. `track_inventory=false` is available for made-to-order items.
`product_image`: `id, product_id, variant_id (nullable → gallery vs variant-specific), path, alt_text, sort_order, is_primary`.
Constraints: unique SKU; at least one active variant before a product can be submitted; a variant with order history cannot be deleted (deactivate only).

### 3.5 Inventory ledger
`stock_movement`: `variant_id, delta, reason (order_reserved | order_cancelled | order_refunded | seller_adjustment | restock | correction), reference (order_item id / user), created_at, actor_id`. Stock decrement is atomic (`UPDATE … SET stock_qty = stock_qty - :q WHERE id=:id AND stock_qty >= :q`, check rows affected). Admin inventory view: low-stock, out-of-stock, by seller; seller view limited to own.

### 3.6 Reviews
`review`: `id, product_id, customer_id, order_item_id (proof of purchase), rating (1–5), title, body, status (pending | published | hidden), created_at`; one review per customer per product; "verified purchase" badge; admin moderation; product `rating_avg/count` recomputed on publish. (Who may review – Q-REV.)

### 3.7 Commission & earnings
- `commission_rule`: scope (global default | category | seller), rate % (Numeric 5,2), effective_from; precedence **seller > category > global**; changes apply to **future** orders only.
- At order time the applied rate and amount are **snapshotted on `order_item`** (`commission_rate, commission_amount, seller_earning`), so later rule changes never rewrite history.
- `seller_payout`: admin records payouts made to a seller (period, amount, reference, notes) – supports "view sales and earnings"; actual money transfer mechanism = Q-PAYOUT.
- Refund reduces the item's earning proportionally.

### 3.8 Commerce tables (as v1, pottery-adjusted)
`user`(+role, password_hash, email_verified_at, is_active) · `seller` profile (+user_id, status pending/approved/rejected/suspended, rejection_reason, approved_by/at, pickup address, bank/payout details *optional*) · `address` · `cart`/`cart_item` (`variant_id`, `qty`, optional `customisation_note` when `is_customisable`) · `order` · `order_item` (variant_id, **seller_id**, product/variant name + SKU + price snapshot, qty, line_total, commission fields, `fulfilment_status` placed→confirmed→packed→shipped→delivered / cancelled / returned, `courier`, `tracking_number`, `shipped_at`, `delivered_at`) · `payment` · `refund` (order_item level, amount, reason, gateway_refund_id, status, requested_by, approved_by) · `webhook_event` (unique event id) · `email_outbox` · `contact_message` · `audit_log` · `email_token`.
Order roll-up status derived from item statuses; per-seller fulfilment inside one customer payment.

### 3.9 Search & filters
Customer filters: category (with descendants), price range (on variant price via `min_price/max_price`), material, colour (via variants), manufacturing type, in-stock only; sort: relevance, price ↑↓, newest, rating. Search: MySQL InnoDB **FULLTEXT** on `product(name, description)` (+ SKU/exact match), pagination. No external search engine initially (cost); revisit if catalogue grows large. Only `status='approved' AND is_available AND seller approved` products appear publicly.

## 4. Product & seller workflows

**Seller onboarding:** register (user account) → seller profile (store name, owner, phone, GST/PAN as already collected, address) → `pending` → admin approves/rejects (reason emailed) → only approved sellers can create products. Suspended sellers' products are hidden.

**Product lifecycle:** `draft` → seller *Submit* → `pending` → admin **Approve** (`approved`, public) or **Reject** (reason; seller edits & resubmits). **Editing an approved product:** changes to descriptive fields/images/material/category re-enter `pending` (the approved version stays live until re-approved – implemented via a `pending_revision` JSON or by gating on "material changes"; rule to confirm, Q-EDIT). **Price and stock updates by the seller apply immediately** without re-approval (confirm Q-EDIT). Seller sees status + rejection reason on dashboard.

**Admin console:** sellers (approve/reject/suspend), categories & attributes (CRUD, ordering), product approval queue (with preview), orders (all, filter by seller/status), refunds (review/approve/execute through gateway), commissions (global/category/seller rules), inventory & sales monitoring (per seller, per category, low stock), reviews moderation, contact messages, audit log.

**Seller dashboard:** profile; products & variants CRUD; image gallery upload; stock/price updates; incoming orders (own items only), mark confirmed/packed/shipped (+courier/tracking), cancel; sales & earnings (gross, commission, net, refunded, paid-out, pending).

**Customer:** browse/search/filter, product page with variant selector (colour/size/finish swatches, price & stock update, per-variant images), cart, addresses, checkout, Razorpay payment, order tracking (per-item status & tracking number), reviews/ratings, cancel (rules TBD).

## 5. Payments, security, email
As v1 (unchanged): server-side totals, atomic stock reservation, Razorpay order creation, **HMAC signature verification on callback**, **verified webhook on raw body with idempotent event handling**, orders marked paid only from server-verified data, stale-reservation release job, refunds via gateway interface, hashed passwords, CSRF, RBAC with object-level ownership checks, rate limiting, hardened image uploads (extension + Pillow verification, size cap, UUID names, resize/thumbnail, stored outside static), audit log. Email via outbox + worker; SES in prod, console/file in dev. Additional pottery-related mails: seller approved/rejected, product approved/rejected, low-stock alert to seller, shipping update to customer, refund processed.

## 6. Migration plan: electronics catalogue → pottery catalogue (no data deleted)

Principle: **expand → backfill → switch → (later, with approval) contract.** Nothing is dropped or truncated in this plan.

1. **Discovery (read-only):** you provide schema and row counts (`mysqldump --no-data`, `SELECT COUNT(*)` per table, `SELECT category, COUNT(*) FROM product GROUP BY category`). Determine which of `product`/`products`, `seller`, `user` actually exist and what they hold.
2. **Backup + restore test** before any migration (full `mysqldump --single-transaction`; restore to scratch DB).
3. **Expand (additive migrations):** create `category`, `attribute_term`, `product_variant`, `product_image`, `stock_movement`, etc.; add new nullable columns to `product` (`seller_id`, `status`, `slug`, `primary_category_id`, `material_id`, `manufacturing_type`, `min_price`, timestamps…). Old columns untouched. Alembic: do **not** run existing revision `d4672cd27a8e` (it drops `product`); stamp a reconciled baseline instead.
4. **Backfill (scripted, idempotent, reviewed with `--sql`/dry-run, run on a restored copy first):**
   - Each existing product → one default `product_variant` (SKU generated `LEG-<id>`, `price = ROUND(price,2)` from Float, `stock_qty` = 0 unless you supply real values).
   - Legacy `is_approved` / absence of it → `status`.
   - Free-text `category` → looked up against new categories; unmatched values → a **hidden "Legacy (Electronics)" category** that is inactive publicly (record preserved, mapping logged in a CSV for review).
   - Existing `image` path → one `product_image` row; files stay on disk.
   - Existing `seller_id`s preserved; products with no seller attach to a placeholder "Legacy / Unassigned" seller owned by the admin.
5. **Recommended handling of electronics records (needs your decision, Q-LEGACY):** mark them `archived` (hidden from the pottery storefront, still queryable by admin, nothing deleted). Alternatives: keep them live, or delete – deletion only after your explicit approval and a verified backup.
6. **Switch code:** routes/templates read new tables; keep old columns written in parallel until the verification period ends (dual-read check script compares counts/prices).
7. **Templates:** replace hard-coded electronics blocks (category strip, featured cards, shop filters, `$` signs) with DB-driven partials (categories from DB, featured = admin-flagged approved products, `₹` Jinja filter with Indian digit grouping). Electronics images in `static/Assests/` are **left on disk, simply unreferenced**; folder-spelling fix handled with a redirect-safe copy, not a rename of the original.
8. **Contract (separate, explicitly approved step, not before go-live + verification):** drop legacy columns (`category` text, `price` Float, `is_approved`, plaintext `password`) and any retired tables.
9. Every migration has a downgrade, is rehearsed on a restored copy, and has a pre-migration RDS snapshot in production.

## 7. Testing (additions)
Pytest + MySQL 8 integration. Pottery-specific: category tree (ancestor/descendant filters, delete protection); variant constraints (unique SKU, ≥1 active variant, stock never negative under concurrent checkout); simple-product/default-variant path; price filter via variants; approval visibility matrix (draft/pending/rejected/archived never public; seller/product suspended hidden); commission precedence & snapshotting; earnings after partial refund; review eligibility; per-seller order visibility (seller A cannot see seller B's items); migration backfill on a seeded electronics dataset incl. idempotent re-run; plus all v1 payment/RBAC/upload/email tests.

## 8. Roadmap (revised phases and gates)  ⚠ = explicit approval needed

| # | Module | Deliverables | Gate |
|---|---|---|---|
| 0 | Baseline & safety | UTF-8 pinned requirements (+missing deps), `.env.example`, `.gitignore`, `pip-audit`, pytest + characterisation tests of current routes, DB discovery + backup procedure | ⚠ schema/dump provided; secrets rotated |
| 1 | Architecture | `create_app`, env config, blueprints, shared base template, error pages, logging, CSRF; `db.py` untouched | ⚠ refactor sign-off |
| 2 | Schema (expand) | additive migrations for users/sellers/catalogue/variants/images/stock; stamped baseline; dev MySQL via docker | ⚠ each migration on real data |
| 3 | Auth & RBAC | hashing, verify email, reset, roles, admin CLI, rate limits, password migration | ⚠ password strategy |
| 4 | Email service | backends, outbox + worker, templates, contact form | – |
| 5 | Seller management | seller registration/profile, admin approve/reject, notifications | – |
| 6 | Categories & attributes | admin CRUD, seed data, public category navigation (replaces hard-coded strip) | ⚠ category tree/attribute lists agreed |
| 7 | Products & variants | seller CRUD, images/gallery, variant editor, stock/price update, submit/approve/reject workflow (port from `db.py`), seller status view | – |
| 8 | Catalogue migration | backfill script, legacy handling, template switch to DB-driven, dual-read verification | ⚠ **run on real data**; legacy handling decision |
| 9 | Storefront | search (FULLTEXT), filters (category/price/material/colour), sort, pagination, product page with variant selector, ₹ formatting, responsive pass | – |
| 10 | Cart & addresses | variant-level cart, guest merge, customisation note, address book | – |
| 11 | Checkout & orders | order creation, stock reservation, per-seller fulfilment, tracking, seller & admin order management, cancellation | – |
| 12 | Payments | gateway interface, Razorpay adapter, signature verify, webhook, reconciliation, refunds | ⚠ Razorpay test keys |
| 13 | Commission & earnings | rules (global/category/seller), snapshots, seller earnings view, payout records, admin sales reports | ⚠ commission policy |
| 14 | Reviews & ratings | verified-purchase reviews, moderation, aggregates | – |
| 15 | Admin console | dashboards, inventory/sales monitoring, audit log | – |
| 16 | Hardening | headers, upload review, load test, indexes, accessibility, mobile/tablet/desktop QA, docs | – |
| 17 | Deployment | Dockerfile, compose (nginx, web, mail-worker, certbot), RDS (private, SG-restricted, automated backups), CloudWatch, runbook, CI | ⚠ **before any paid AWS resource**; itemised cost estimate first |
| 18 | Go-live | domain + HTTPS, SES verified, Razorpay live, backup restore drill, smoke tests | ⚠ final approval |

Indicative effort (single developer): phases 0–4 ≈ 2–3 wks; 5–9 ≈ 5–6 wks; 10–14 ≈ 5–6 wks; 15–18 ≈ 3 wks. Re-estimated after phases 0–2. Each module is built, tested and demoed before the next starts.

## 9. Deployment & documentation
As v1: single EC2 with Docker Compose in ap-south-1; private RDS MySQL reachable only from the EC2 security group, encrypted, automated backups (≥7 days) plus pre-release snapshots; uploads on a backed-up volume initially, S3 later via storage interface; domain stays configurable; nothing provisioned without your approval and an itemised estimate. Docs: README, ARCHITECTURE, DATA_MODEL (incl. catalogue/variant diagrams), ENVIRONMENT, DEPLOYMENT, RUNBOOK, PAYMENTS, CATALOGUE_MIGRATION, TESTING.

## 10. Open questions

**Pottery/catalogue**
- **Q-CAT:** Is the proposed tree OK? "Ceramic Products", "Terracotta Products" and "Handmade Pottery" read like *material/type* groupings that overlap the other categories. My recommendation: keep them as **top-level browse categories *and* as filters** (material / manufacturing type), so a product can sit in "Garden Pots" while still appearing under "Terracotta". Confirm or give your own tree.
- **Q-ATTR:** Initial lists for materials, techniques, finishes, colours (I'll seed sensible defaults you can edit).
- **Q-CUSTOM:** "Customised Pottery Products": what do customers customise (name/text, colour, size, photo)? Needs production lead time, no returns? Proposed baseline: cart-line free-text note + longer lead time display; no design-proof/approval flow.
- **Q-CARE:** Add optional fields like food-safe, microwave-safe, dishwasher-safe, lead-free, care instructions? (Not added unless you say yes.)
- **Q-EDIT:** When a seller edits an *approved* product: re-approval for content/images/category changes, but immediate effect for price/stock – agreed?
- **Q-REV:** Reviews only from verified purchasers, admin-moderated before publishing?
- **Q-LEGACY:** What to do with the existing electronics records – archive hidden (recommended), keep visible, or delete later with approval?

**Carried over (still open)**
- **Q-PAYOUT:** Commission is configurable (confirmed). How are sellers paid – platform collects everything and pays out manually (recorded in the system) or Razorpay Route split settlements? Payout schedule?
- **Q-PWD:** Existing plaintext passwords – auto-convert to hashes (backed-up one-time migration) or force reset?
- **Q-SELLERS:** Existing `seller` rows: match to users by email + claim link, or re-register?
- **Q-SHIP:** Shipping (flat / weight-based / per-seller / free threshold; fragile-item packaging), GST handling and invoices, returns/refund policy and window (breakage in transit is a big pottery issue).
- **Q-CHECKOUT:** Guest checkout? Cash on delivery? Multi-seller order = one payment, per-seller fulfilment (my proposal)?
- **Q-DB:** Local MySQL schema/row counts/version (see §6.1).
- **Q-AWS:** Who creates AWS resources (you, or I prepare scripts for review only)? Budget ceiling?
- **Q-URL:** Keep old URLs via redirects (my default)?
- **Q-RAZORPAY:** Test keys/webhook secret via env only; KYC status.

*Already answered by your correction:* seller approval is required (admin approves/rejects sellers); commission is admin-configurable; refunds are admin-managed; pottery categories and product fields as listed.

## 11. Approval requested
1. Approve this v2 plan and phase order (or tell me what to change).
2. Answer the Q-items above or accept my stated defaults.
3. Permission to start **Phase 0 only** (non-destructive: requirements, config templates, tests, DB discovery/backup scripts; no migrations, no changes to live data or AWS).
