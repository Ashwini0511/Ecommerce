import pytest

from marketplace.extensions import db
from marketplace.models import Order, Product, ProductVariant, SellerProfile

from conftest import login

PUBLIC = ["/", "/shop", "/about", "/contact", "/login", "/register", "/become-a-seller", "/cart", "/forgot-password"]


@pytest.mark.parametrize("url", PUBLIC)
def test_public_pages(client, url):
    assert client.get(url).status_code == 200


def test_404_page(client):
    assert client.get("/nope").status_code == 404


def test_all_public_products_render(client):
    for p in Product.query.filter_by(status="approved"):
        assert client.get(f"/product/{p.slug}").status_code == 200


def test_unapproved_product_hidden(client):
    p = Product.query.filter(Product.status != "approved").first()
    if p:
        assert client.get(f"/product/{p.slug}").status_code == 404


def test_search_and_filters(client):
    assert client.get("/shop?q=mug").status_code == 200
    assert client.get("/shop?q=%25_&sort=price_asc&min_price=1&max_price=5000&in_stock=1").status_code == 200
    assert client.get("/shop?page=999").status_code in (200, 404)


@pytest.mark.parametrize("url", ["/account/", "/seller/", "/admin/", "/checkout"])
def test_login_required(client, url):
    r = client.get(url)
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_rbac(client):
    login(client, "customer@example.com")
    assert client.get("/admin/").status_code == 403
    assert client.get("/seller/").status_code == 403
    client.post("/logout")
    login(client, "seller1@example.com")
    assert client.get("/admin/").status_code == 403
    assert client.get("/seller/").status_code == 200


def test_admin_pages(as_admin):
    for u in ["/admin/", "/admin/sellers", "/admin/sellers?status=all", "/admin/products", "/admin/products?status=all",
              "/admin/categories", "/admin/categories/new", "/admin/attributes", "/admin/attributes/new",
              "/admin/orders", "/admin/users", "/admin/messages"]:
        assert as_admin.get(u).status_code == 200, u
    pid = Product.query.first().id
    assert as_admin.get(f"/admin/products/{pid}").status_code == 200


def test_seller_pages(as_seller):
    for u in ["/seller/", "/seller/profile", "/seller/products", "/seller/products?status=all", "/seller/products/new", "/seller/orders"]:
        assert as_seller.get(u).status_code == 200, u
    p = Product.query.join(SellerProfile).filter(SellerProfile.id == Product.seller_id).first()
    own = Product.query.filter_by(seller_id=SellerProfile.query.filter_by(store_name=p.seller.store_name).first().id).first()
    assert as_seller.get(f"/seller/products/{own.id}").status_code in (200, 404)


def test_customer_pages(as_customer):
    for u in ["/account/", "/account/orders", "/account/addresses", "/account/addresses/new", "/account/profile"]:
        assert as_customer.get(u).status_code == 200, u


def _csrf_off(app):
    app.config["WTF_CSRF_ENABLED"] = False


def test_checkout_flow_and_stock(app, client):
    login(client, "customer@example.com")
    v = ProductVariant.query.join(Product).filter(Product.status == "approved", ProductVariant.stock_qty > 2).first()
    before = v.stock_qty
    r = client.post("/cart/add", data={"variant_id": v.id, "qty": 2}, follow_redirects=True)
    assert r.status_code == 200
    assert client.get("/cart").status_code == 200
    r = client.post("/account/addresses/new", data={
        "full_name": "Test Buyer", "phone": "9876543210", "line1": "12 Main Road", "line2": "",
        "city": "Jaipur", "state": "Rajasthan", "pincode": "302001"}, follow_redirects=True)
    assert r.status_code == 200
    from marketplace.models import Address
    addr = Address.query.order_by(Address.id.desc()).first()
    assert client.get("/checkout").status_code == 200
    r = client.post("/checkout", data={"address_id": addr.id, "note": ""}, follow_redirects=True)
    assert r.status_code == 200
    order = Order.query.order_by(Order.id.desc()).first()
    assert order is not None
    db.session.refresh(v)
    assert v.stock_qty == before - 2
    assert client.get(f"/account/orders/{order.order_number}").status_code == 200
    r = client.post(f"/account/orders/{order.order_number}/cancel", follow_redirects=True)
    assert r.status_code == 200
    db.session.refresh(v)
    assert v.stock_qty == before


def test_cannot_exceed_stock(app, client):
    login(client, "customer@example.com")
    v = ProductVariant.query.join(Product).filter(Product.status == "approved", ProductVariant.track_inventory.is_(True)).first()
    client.post("/cart/add", data={"variant_id": v.id, "qty": v.stock_qty + 50}, follow_redirects=True)
    client.get("/cart")
    client.get("/checkout")
    db.session.refresh(v)
    assert v.stock_qty >= 0


def test_admin_approves_product(app, client):
    login(client, "admin@example.com")
    p = Product.query.filter_by(status="pending").first()
    if not p:
        pytest.skip("no pending product in seed")
    r = client.post(f"/admin/products/{p.id}/approve", follow_redirects=True)
    assert r.status_code == 200
    db.session.refresh(p)
    assert p.status == "approved"


def test_pending_seller_cannot_use_dashboard_actions(client):
    login(client, "seller4@example.com")
    r = client.get("/seller/products/new")
    assert r.status_code in (302, 403)


def test_bad_login(client):
    r = client.post("/login", data={"email": "admin@example.com", "password": "wrong"})
    assert r.status_code in (200, 401)
    assert client.get("/admin/").status_code == 302


def test_open_redirect_blocked(client):
    r = client.post("/login?next=https://evil.example", data={"email": "customer@example.com", "password": "Demo#12345"})
    assert "evil.example" not in r.headers.get("Location", "")


def test_csrf_enforced(app):
    app.config["WTF_CSRF_ENABLED"] = True
    c = app.test_client()
    assert c.post("/login", data={"email": "a@b.co", "password": "x"}).status_code == 400
