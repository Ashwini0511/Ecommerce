# FEATURE_STATUS.md

Legend: ✅ Completed & working · 🟡 Partially implemented · ❌ Not implemented · 🐞 Implemented but buggy · 🔒 Needs security/performance work
(Status is by code reading; the app was not run. A feature can carry several tags.)

## Public storefront
| Feature | Status | Evidence / gap |
|---|---|---|
| Home page layout | ✅ (visual) 🐞 | Renders, but featured products and categories are hard-coded HTML; `products` passed by `routes.py:22` is unused. Buttons use dead URLs `/templates/shop.html` (`index.html:44-45,181`, `base.html:34-35,171`). Footer links `/templates/...` also dead. |
| Shop listing | 🟡 🐞 | Lists all products from DB. Sidebar category/price checkboxes (`shop.html`) are static – `/shop` ignores query params. Missing-image fallback `Assets/default.png` doesn't exist (folder is spelled `Assests`). References non-existent `is_new`, `review_count`. No pagination, sorting, search. Shows unapproved products. |
| Product detail | 🟡 🐞 | Works for products with images; `url_for('static', filename=product.image)` breaks/yields bad URL when image is empty. "Add to Cart"/"Buy Now" buttons do nothing. |
| Search | ❌ | Claimed in README; no search box handler. |
| Contact page | 🟡 | Form `action="#"` – submissions go nowhere; no model, no email. Newsletter forms (base/index/shop/contact) are also inert. |
| Static info pages (About, FAQ, Shipping, Returns, Privacy, My Account, Order Tracking) | ❌ | All footer links are `href="#"`. |

## Accounts
| Feature | Status | Evidence / gap |
|---|---|---|
| Sign up | 🐞 🔒 | Works, but plaintext password, no validation (length, email format), duplicate *username* not pre-checked, raw exception text flashed (`routes.py:77`). |
| Sign in | 🐞 🔒 | Plaintext comparison; `sign.html` also asks for "username" (never read) and has `type="username"` (invalid); flash messages are not rendered on this page so errors are invisible. |
| Logout | ✅ 🔒 | Works but is a GET (CSRF-able logout). |
| Forgot password | ❌ | Page exists; form posts to `/templates/forgotpassword.html`; no route in active app, no token/e-mail logic. |
| Email verification, profile, address book | ❌ | – |
| "Logged-in state" in UI | ❌ | Navbar always shows SignUp/Login regardless of session. |

## Seller / admin
| Feature | Status | Evidence / gap |
|---|---|---|
| Seller registration | 🟡 🐞 | Creates a `Seller` row; not tied to a user or login; GST uniqueness not pre-checked (falls to IntegrityError → raw error flashed); no approval/verification. |
| Seller login / dashboard | ❌ | `admin.html` is titled "Seller Dashboard" but is open to everyone. |
| Add product | 🐞 🔒 | No auth; `static/Uploads` not in repo → `FileNotFoundError` on first upload; no seller link; `float()` on unvalidated input; no file-type/size limits; filename collisions overwrite. |
| Delete product | 🔒 | POST-only (good) but no auth/ownership/CSRF. |
| Edit product | ❌ | Comment placeholder only (`admin.html`). |
| Admin approval of products | 🟡 | Exists only in legacy `db.py` (`/admin/products/pending`, approve) and its template `pending_products.html` **does not exist**. Not in active app. |
| Admin user/order management | ❌ | README claims it. |

## Commerce core
| Feature | Status |
|---|---|
| Cart | ❌ |
| Checkout / orders / order history | ❌ |
| Payments | ❌ |
| Inventory/stock | ❌ |
| Wishlist (heart icon), reviews/ratings submission | ❌ (rating column only) |
| Coupons, shipping, tax/GST invoicing | ❌ |
| REST/JSON API | ❌ (README claims it) |

## Platform
| Feature | Status |
|---|---|
| DB migrations | 🟡 – single migration tied to legacy MySQL schema; active app uses `create_all()` |
| Tests | ❌ |
| Logging / error pages (404/500) | ❌ |
| CSRF protection | ❌ |
| Responsive UI | 🟡 – hamburger JS (`index.js`) loaded only if a page includes it; will throw on pages without `.hamburger` |
| Deployment files (WSGI, Docker, nginx, systemd, CI) | ❌ |
| Documentation | 🟡 – README overstates features; no setup/run instructions |

## Summary count
✅ 2 · 🟡 9 · 🐞 8 · ❌ ~25 · 🔒 overlaps most of the above.
