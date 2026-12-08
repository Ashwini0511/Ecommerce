"""Development demo data: pottery categories, attributes, sellers and products, with generated SVG illustrations.

`flask seed-demo` is idempotent (safe to run repeatedly) and refuses to run in production.
Real sellers upload real photos; these illustrations only make the demo shop look complete.
"""
import os
from decimal import Decimal

from flask import current_app
from werkzeug.security import generate_password_hash

from .extensions import db
from .models import (ATTR_COLOUR, ATTR_FINISH, ATTR_MATERIAL, ATTR_TECHNIQUE, PRODUCT_APPROVED, PRODUCT_PENDING,
                     ROLE_ADMIN, ROLE_CUSTOMER, ROLE_SELLER, SELLER_APPROVED, SELLER_PENDING, Address,
                     AttributeTerm, Category, Product, ProductImage, ProductVariant, SellerProfile, User, utcnow)
from .services.text import slugify

COLOURS = {  # slug: (name, hex)
    "terracotta": ("Terracotta", "#B85C38"), "white": ("Ivory White", "#EFE6D6"), "blue": ("Cobalt Blue", "#2F5D8A"),
    "green": ("Sage Green", "#7A8F6B"), "black": ("Charcoal", "#3A3532"), "yellow": ("Mustard", "#D6A23A"),
    "pink": ("Blush Pink", "#D9A89A"), "brown": ("Earth Brown", "#7B5B45"), "grey": ("Stone Grey", "#9AA0A6"),
}
MATERIALS = ["Ceramic", "Terracotta", "Clay", "Porcelain", "Stoneware", "Earthenware"]
TECHNIQUES = ["Wheel-thrown", "Hand-built", "Slip-cast", "Moulded", "Hand-painted"]
FINISHES = ["Glossy", "Matte", "Unglazed", "Rustic", "Crackle"]

# (name, parent name or None, sort)
CATEGORIES = [
    ("Ceramic Products", None), ("Terracotta Products", None), ("Handmade Pottery", None),
    ("Kitchen and Dining", None), ("Cups and Mugs", "Kitchen and Dining"), ("Plates and Bowls", "Kitchen and Dining"),
    ("Vases and Planters", None), ("Garden Pots", None), ("Decorative Pottery", None), ("Home Decor", None),
    ("Ceramic Lamps", "Home Decor"), ("Pottery Gift Items", None), ("Customised Pottery Products", None),
]

SELLERS = [
    ("seller1@example.com", "Meera Kulkarni", "Kiln & Co. Studio", "Pune", "Maharashtra", SELLER_APPROVED,
     "A small studio making wheel-thrown stoneware for everyday use."),
    ("seller2@example.com", "Ravi Prajapati", "Prajapati Terracotta", "Jaipur", "Rajasthan", SELLER_APPROVED,
     "Third-generation terracotta potters, supplying garden and home pottery."),
    ("seller3@example.com", "Anita Das", "Blue Glaze Ceramics", "Khurja", "Uttar Pradesh", SELLER_APPROVED,
     "Glazed ceramic tableware, lamps and gift sets."),
    ("seller4@example.com", "Sunil Rao", "Rao Clayworks", "Mysuru", "Karnataka", SELLER_PENDING,
     "New studio awaiting approval."),
]

# kind, name, category, seller idx, material, technique, make, finish, colour slugs, sizes [(label, price, compare, stock)], desc
PRODUCTS = [
    ("vase", "Slim Neck Ceramic Vase", "Vases and Planters", 0, "Ceramic", "Wheel-thrown", "handmade", "Matte",
     ["white", "blue"], [("Medium · 22 cm", 1450, 1800, 14), ("Large · 30 cm", 2150, None, 8)],
     "Wheel-thrown ceramic vase with a soft matte glaze. Holds fresh stems or looks lovely on its own."),
    ("mug", "Everyday Stoneware Mug", "Cups and Mugs", 0, "Stoneware", "Wheel-thrown", "handmade", "Glossy",
     ["blue", "white", "brown"], [("300 ml", 450, 550, 40)],
     "A comfortable, well-balanced mug with a wide handle. Sturdy stoneware, glazed inside and out."),
    ("bowl", "Rustic Serving Bowl", "Plates and Bowls", 0, "Stoneware", "Hand-built", "handmade", "Rustic",
     ["brown", "green"], [("Small · 18 cm", 850, None, 20), ("Large · 26 cm", 1350, 1600, 11)],
     "A generous hand-built bowl for salads, fruit or pasta, with a textured speckled finish."),
    ("planter", "Classic Terracotta Planter", "Garden Pots", 1, "Terracotta", "Moulded", "machine_made", "Unglazed",
     ["terracotta"], [("8 inch", 280, None, 120), ("10 inch", 420, None, 90), ("14 inch", 780, 899, 45)],
     "Breathable unglazed terracotta with a drainage hole. A dependable pot for herbs, succulents and shrubs."),
    ("planter", "Hand-Painted Garden Pot", "Garden Pots", 1, "Terracotta", "Hand-painted", "handmade", "Matte",
     ["yellow", "blue"], [("10 inch", 650, 799, 30)],
     "Terracotta pot hand-painted with a bold border, finished with a weather-resistant coat."),
    ("jar", "Terracotta Storage Jar with Lid", "Terracotta Products", 1, "Terracotta", "Wheel-thrown", "handmade", "Unglazed",
     ["terracotta", "brown"], [("1 litre", 520, None, 25)],
     "Natural clay storage jar with a snug lid. Keeps dry goods fresh and looks great on an open shelf."),
    ("plate", "Glazed Dinner Plate (Set of 2)", "Plates and Bowls", 2, "Ceramic", "Slip-cast", "machine_made", "Glossy",
     ["white", "green", "pink"], [("26 cm", 899, 1099, 60)],
     "Two chip-resistant ceramic dinner plates with a gentle raised rim and smooth glossy glaze."),
    ("lamp", "Ceramic Table Lamp", "Ceramic Lamps", 2, "Ceramic", "Slip-cast", "machine_made", "Glossy",
     ["blue", "white"], [("Table · 35 cm", 2450, 2999, 9)],
     "Ceramic-base table lamp with a linen-look shade. Warm light for bedside tables and reading corners."),
    ("vase", "Crackle Glaze Bud Vase", "Decorative Pottery", 2, "Porcelain", "Slip-cast", "machine_made", "Crackle",
     ["white", "grey"], [("15 cm", 590, None, 35)],
     "A small porcelain bud vase with a fine crackle glaze. Perfect for a single stem."),
    ("mug", "Gift Set: Two Mugs & Coaster Tray", "Pottery Gift Items", 2, "Ceramic", "Moulded", "machine_made", "Glossy",
     ["pink", "blue"], [("Set of 2", 1299, 1599, 18)],
     "Two ceramic mugs with a matching tray, boxed and ready to gift."),
    ("bowl", "Hand-Thrown Soup Bowl", "Handmade Pottery", 0, "Clay", "Wheel-thrown", "handmade", "Rustic",
     ["brown", "black"], [("450 ml", 520, None, 28)],
     "Each bowl is thrown by hand, so no two are exactly alike. Food-grade glaze; wash by hand for best results."),
    ("planter", "Hanging Ceramic Planter", "Vases and Planters", 2, "Ceramic", "Moulded", "machine_made", "Matte",
     ["white", "green"], [("6 inch", 480, None, 40)],
     "A compact ceramic planter with a jute hanger, ideal for trailing plants near a window."),
    ("vase", "Terracotta Tabletop Vase", "Terracotta Products", 1, "Terracotta", "Wheel-thrown", "handmade", "Rustic",
     ["terracotta"], [("20 cm", 690, 790, 22)],
     "A warm, earthy vase with a hand-finished rustic surface, at home with dried grasses or fresh flowers."),
    ("jar", "Name-Engraved Pottery Jar", "Customised Pottery Products", 1, "Clay", "Hand-built", "handmade", "Matte",
     ["white", "terracotta"], [("Standard", 990, None, 0)],
     "A hand-built jar with a name or short message engraved to your request. Made to order."),
    ("mug", "Speckled Cappuccino Cup", "Cups and Mugs", 0, "Stoneware", "Wheel-thrown", "handmade", "Matte",
     ["white", "grey"], [("180 ml", 380, None, 5)],
     "A small speckled cup for cappuccinos and espressos. Stackable and dishwasher friendly."),
    ("bowl", "Ceramic Fruit Bowl", "Ceramic Products", 2, "Ceramic", "Moulded", "machine_made", "Glossy",
     ["yellow", "white"], [("24 cm", 760, 899, 16)],
     "Wide ceramic bowl with a bright glaze that doubles as a centrepiece for the dining table."),
    ("vase", "Studio Vase (awaiting approval)", "Vases and Planters", 3, "Stoneware", "Hand-built", "handmade", "Matte",
     ["grey"], [("25 cm", 1750, None, 6)], "Demo product pending review by the admin."),
]


# ---- illustrations -------------------------------------------------------------------------------
def _shade(hex_colour, factor):
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    f = (lambda c: int(c + (255 - c) * factor)) if factor > 0 else (lambda c: int(c * (1 + factor)))
    return f"#{f(r):02x}{f(g):02x}{f(b):02x}"


def art_svg(kind, colour):
    c, dark, light = colour, _shade(colour, -0.22), _shade(colour, 0.35)
    tint = _shade(colour, 0.88)
    shapes = {
        "vase": f"""<path d="M170 90h60c0 22 4 38 24 62 26 30 44 62 44 100 0 50-34 78-98 78s-98-28-98-78c0-38 18-70 44-100 20-24 24-40 24-62z" fill="url(#g)"/>
<ellipse cx="200" cy="90" rx="30" ry="7" fill="{dark}"/><path d="M104 238Q200 266 296 238" stroke="{dark}" stroke-width="5" fill="none" opacity=".45"/>
<ellipse cx="150" cy="240" rx="12" ry="60" fill="#fff" opacity=".2"/>""",
        "mug": f"""<path d="M280 160h20c36 0 36 80 0 80h-20" fill="none" stroke="{dark}" stroke-width="22" stroke-linecap="round"/>
<path d="M120 130h160v150c0 34-22 54-56 54h-48c-34 0-56-20-56-54z" fill="url(#g)"/>
<ellipse cx="200" cy="130" rx="80" ry="12" fill="{dark}"/><ellipse cx="200" cy="131" rx="70" ry="8" fill="#3b2a22" opacity=".85"/>
<ellipse cx="152" cy="230" rx="10" ry="56" fill="#fff" opacity=".2"/>""",
        "bowl": f"""<path d="M70 170h260c0 90-56 150-130 150S70 260 70 170z" fill="url(#g)"/>
<ellipse cx="200" cy="170" rx="130" ry="16" fill="{dark}"/><ellipse cx="200" cy="172" rx="118" ry="11" fill="{_shade(colour, -0.4)}" opacity=".7"/>
<rect x="160" y="316" width="80" height="14" rx="5" fill="{dark}"/><path d="M96 200q10 70 62 100" stroke="#fff" stroke-width="10" stroke-linecap="round" fill="none" opacity=".2"/>""",
        "plate": f"""<ellipse cx="200" cy="262" rx="172" ry="44" fill="{dark}"/><ellipse cx="200" cy="248" rx="172" ry="44" fill="url(#g)"/>
<ellipse cx="200" cy="250" rx="118" ry="27" fill="{light}" opacity=".55"/><ellipse cx="200" cy="250" rx="118" ry="27" fill="none" stroke="{dark}" stroke-width="2" opacity=".4"/>""",
        "planter": f"""<path d="M200 150C190 100 150 78 124 90c8 42 40 60 76 60z" fill="#6f8a5a"/><path d="M200 150c10-50 50-72 76-60-8 42-40 60-76 60z" fill="#5d7a4b"/>
<path d="M200 150c-16-60 0-100 0-110 14 22 26 62 0 110z" fill="#7c9a68"/>
<path d="M112 172h176l-22 148c-2 12-10 16-22 16h-88c-12 0-20-4-22-16z" fill="url(#g)"/>
<rect x="100" y="150" width="200" height="36" rx="10" fill="{dark}"/><rect x="100" y="150" width="200" height="12" rx="6" fill="#fff" opacity=".15"/>""",
        "lamp": f"""<path d="M120 80h160l32 124H88z" fill="#f3e8d6"/><path d="M120 80h160l32 124H88z" fill="url(#glow)"/>
<rect x="188" y="204" width="24" height="26" fill="{dark}"/>
<path d="M162 230h76c10 20 30 40 30 72 0 24-22 34-68 34s-68-10-68-34c0-32 20-52 30-72z" fill="url(#g)"/>
<ellipse cx="170" cy="290" rx="9" ry="38" fill="#fff" opacity=".2"/>""",
        "jar": f"""<circle cx="200" cy="112" r="17" fill="{dark}"/><rect x="118" y="126" width="164" height="28" rx="11" fill="{dark}"/>
<path d="M126 156h148c14 40 22 80 22 118 0 40-28 62-96 62s-96-22-96-62c0-38 8-78 22-118z" fill="url(#g)"/>
<ellipse cx="152" cy="250" rx="10" ry="58" fill="#fff" opacity=".2"/><path d="M110 250Q200 272 290 250" stroke="{dark}" stroke-width="5" fill="none" opacity=".4"/>""",
    }
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400" role="img" aria-label="{kind} illustration">
<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{tint}"/><stop offset="1" stop-color="#f7f1e8"/></linearGradient>
<linearGradient id="g" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{light}"/><stop offset=".45" stop-color="{c}"/><stop offset="1" stop-color="{dark}"/></linearGradient>
<radialGradient id="glow" cx=".5" cy=".7" r=".7"><stop offset="0" stop-color="#fff6d6"/><stop offset="1" stop-color="#f3e8d6"/></radialGradient></defs>
<rect width="400" height="400" fill="url(#bg)"/><ellipse cx="200" cy="338" rx="120" ry="13" fill="#000" opacity=".12"/>
{shapes[kind]}</svg>"""


def ensure_art(kind, colour_slug):
    rel = f"img/demo/{kind}-{colour_slug}.svg"
    path = os.path.join(current_app.static_folder, rel)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(art_svg(kind, COLOURS[colour_slug][1]))
    return rel


# ---- seeding -------------------------------------------------------------------------------------
def _term(kind, name, hex_=None):
    slug = slugify(name)
    term = AttributeTerm.query.filter_by(type=kind, slug=slug).first()
    if not term:
        term = AttributeTerm(type=kind, name=name, slug=slug, hex=hex_)
        db.session.add(term)
        db.session.flush()
    return term


def _user(email, name, role, password):
    user = User.query.filter_by(email=email).first()
    if not user:
        user = User(email=email, name=name, role=role, password_hash=generate_password_hash(password))
        db.session.add(user)
        db.session.flush()
    return user


def seed(password):
    created = {"products": 0}
    terms = {k: {} for k in (ATTR_MATERIAL, ATTR_TECHNIQUE, ATTR_FINISH, ATTR_COLOUR)}
    for n in MATERIALS:
        terms[ATTR_MATERIAL][n] = _term(ATTR_MATERIAL, n)
    for n in TECHNIQUES:
        terms[ATTR_TECHNIQUE][n] = _term(ATTR_TECHNIQUE, n)
    for n in FINISHES:
        terms[ATTR_FINISH][n] = _term(ATTR_FINISH, n)
    for slug, (name, hex_) in COLOURS.items():
        terms[ATTR_COLOUR][slug] = _term(ATTR_COLOUR, name, hex_)

    cats = {}
    for i, (name, parent) in enumerate(CATEGORIES):
        cat = Category.query.filter_by(slug=slugify(name)).first()
        if not cat:
            cat = Category(name=name, slug=slugify(name), sort_order=i * 10,
                           parent_id=cats[parent].id if parent else None)
            db.session.add(cat)
            db.session.flush()
        cats[name] = cat

    _user("admin@example.com", "Platform Admin", ROLE_ADMIN, password)
    customer = _user("customer@example.com", "Priya Sharma", ROLE_CUSTOMER, password)
    if not customer.addresses:
        db.session.add(Address(user_id=customer.id, full_name="Priya Sharma", phone="9876543210",
                               line1="12, Lake View Apartments", line2="Koregaon Park", city="Pune",
                               state="Maharashtra", pincode="411001", is_default=True))
    sellers = []
    for email, owner, store, city, state, status, desc in SELLERS:
        user = _user(email, owner, ROLE_SELLER, password)
        profile = user.seller_profile or SellerProfile.query.filter_by(user_id=user.id).first()
        if not profile:
            profile = SellerProfile(user_id=user.id, store_name=store, owner_name=owner, phone="9812345670",
                                    city=city, state=state, description=desc, status=status,
                                    reviewed_at=utcnow() if status == SELLER_APPROVED else None)
            db.session.add(profile)
            db.session.flush()
        sellers.append(profile)

    now = utcnow()
    for idx, (kind, name, cat, s_idx, mat, tech, make, finish, colours, sizes, desc) in enumerate(PRODUCTS):
        slug = slugify(name, 90)
        if Product.query.filter_by(slug=slug).first():
            continue
        pending = sellers[s_idx].status != SELLER_APPROVED
        product = Product(seller_id=sellers[s_idx].id, category_id=cats[cat].id, name=name, slug=slug,
                          description=desc, material_id=terms[ATTR_MATERIAL][mat].id,
                          technique_id=terms[ATTR_TECHNIQUE][tech].id, manufacturing_type=make,
                          is_featured=idx in (0, 1, 3, 6, 7, 9), is_customisable=cat.startswith("Customised"),
                          status=PRODUCT_PENDING if pending else PRODUCT_APPROVED,
                          published_at=None if pending else now)
        db.session.add(product)
        db.session.flush()
        n = 0
        for colour in colours:
            for label, price, compare, stock in sizes:
                n += 1
                variant = ProductVariant(
                    product_id=product.id, sku=f"P{idx + 1:02d}-{colour[:3].upper()}-{n}",
                    title=" / ".join([label, COLOURS[colour][0]]), size_label=label,
                    colour_id=terms[ATTR_COLOUR][colour].id, finish_id=terms[ATTR_FINISH][finish].id,
                    price=Decimal(price), compare_at_price=Decimal(compare) if compare else None,
                    stock_qty=stock, track_inventory=not cat.startswith("Customised"), sort_order=n)
                db.session.add(variant)
        db.session.add(ProductImage(product_id=product.id, path=ensure_art(kind, colours[0]),
                                    alt_text=name, is_primary=True))
        for extra in colours[1:2]:
            db.session.add(ProductImage(product_id=product.id, path=ensure_art(kind, extra), alt_text=name, sort_order=1))
        db.session.flush()
        product.refresh_price_range()
        created["products"] += 1
    ensure_art("jar", "terracotta")  # also used as the shop placeholder
    db.session.commit()
    return (f"Seeded {created['products']} products, {len(cats)} categories. Demo logins "
            f"(password you chose): admin@example.com, seller1@example.com … seller4@example.com (pending), "
            f"customer@example.com")
