"""WTForms definitions (server-side validation for every user input)."""
import re

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from wtforms import (BooleanField, DecimalField, IntegerField, PasswordField, SelectField, StringField,
                     TextAreaField)
from wtforms.validators import (DataRequired, Email, EqualTo, Length, NumberRange, Optional, Regexp,
                                ValidationError)

from .models import ATTRIBUTE_TYPES, MANUFACTURING_TYPES

INDIAN_STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
    "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
    "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Andaman and Nicobar Islands", "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Jammu and Kashmir", "Ladakh", "Lakshadweep",
    "Puducherry",
]
STATE_CHOICES = [("", "Select state")] + [(s, s) for s in INDIAN_STATES]

PHONE = Regexp(r"^(\+91[\s-]?)?[6-9]\d{9}$", message="Enter a valid 10-digit Indian mobile number.")
PINCODE = Regexp(r"^[1-9]\d{5}$", message="Enter a valid 6-digit pincode.")
GST = Regexp(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$", message="Enter a valid 15-character GSTIN.")


def strong_password(form, field):
    pw = field.data or ""
    if len(pw) < 8:
        raise ValidationError("Use at least 8 characters.")
    if not (re.search(r"[A-Za-z]", pw) and re.search(r"\d", pw)):
        raise ValidationError("Use a mix of letters and numbers.")


def _strip(value):
    return value.strip() if isinstance(value, str) else value


class Form(FlaskForm):
    class Meta:
        def bind_field(self, form, unbound_field, options):
            filters = list(unbound_field.kwargs.get("filters", []))
            if unbound_field.field_class in (StringField, TextAreaField):
                filters.append(_strip)
            return super().bind_field(form, unbound_field.__class__(
                unbound_field.field_class, *unbound_field.args, **{**unbound_field.kwargs, "filters": filters}),
                options)


# ---- auth --------------------------------------------------------------------------------------
class LoginForm(Form):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=190)])
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Keep me signed in")


class RegisterForm(Form):
    name = StringField("Full name", validators=[DataRequired(), Length(max=100)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=190)])
    phone = StringField("Mobile number (optional)", validators=[Optional(), PHONE])
    password = PasswordField("Password", validators=[DataRequired(), strong_password])
    confirm = PasswordField("Confirm password", validators=[DataRequired(), EqualTo("password", "Passwords do not match.")])


class SellerRegisterForm(RegisterForm):
    store_name = StringField("Store / studio name", validators=[DataRequired(), Length(max=100)])
    phone = StringField("Business mobile number", validators=[DataRequired(), PHONE])
    gst = StringField("GSTIN (if registered)", validators=[Optional(), GST])
    city = StringField("City", validators=[DataRequired(), Length(max=80)])
    state = SelectField("State", choices=STATE_CHOICES, validators=[DataRequired(message="Select a state.")])
    description = TextAreaField("About your pottery business", validators=[Optional(), Length(max=2000)])

    def validate_gst(self, field):
        if field.data:
            field.data = field.data.upper()


class ForgotPasswordForm(Form):
    email = StringField("Email", validators=[DataRequired(), Email()])


class ResetPasswordForm(Form):
    password = PasswordField("New password", validators=[DataRequired(), strong_password])
    confirm = PasswordField("Confirm new password",
                            validators=[DataRequired(), EqualTo("password", "Passwords do not match.")])


class ProfileForm(Form):
    name = StringField("Full name", validators=[DataRequired(), Length(max=100)])
    phone = StringField("Mobile number", validators=[Optional(), PHONE])


class ChangePasswordForm(Form):
    current = PasswordField("Current password", validators=[DataRequired()])
    password = PasswordField("New password", validators=[DataRequired(), strong_password])
    confirm = PasswordField("Confirm new password",
                            validators=[DataRequired(), EqualTo("password", "Passwords do not match.")])


# ---- customer ----------------------------------------------------------------------------------
class AddressForm(Form):
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=100)])
    phone = StringField("Mobile number", validators=[DataRequired(), PHONE])
    line1 = StringField("Address line 1", validators=[DataRequired(), Length(max=200)])
    line2 = StringField("Address line 2 (optional)", validators=[Optional(), Length(max=200)])
    city = StringField("City", validators=[DataRequired(), Length(max=80)])
    state = SelectField("State", choices=STATE_CHOICES, validators=[DataRequired(message="Select a state.")])
    pincode = StringField("Pincode", validators=[DataRequired(), PINCODE])
    is_default = BooleanField("Make this my default address")


class ContactForm(Form):
    name = StringField("Your name", validators=[DataRequired(), Length(max=100)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=190)])
    subject = StringField("Subject", validators=[DataRequired(), Length(max=150)])
    message = TextAreaField("Message", validators=[DataRequired(), Length(min=10, max=4000)])


class CheckoutForm(Form):
    address_id = IntegerField("Delivery address", validators=[DataRequired(message="Choose a delivery address.")])
    note = TextAreaField("Note to seller (optional)", validators=[Optional(), Length(max=500)])


# ---- seller: products --------------------------------------------------------------------------
def _dim(label):
    return DecimalField(label, places=1, validators=[Optional(), NumberRange(min=0.1, max=1000)])


class VariantFields:
    """Mixin: fields shared by the variant form and the 'first variant' of a new product."""
    sku = StringField("SKU (leave blank to generate)", validators=[Optional(), Length(max=64),
                                                                    Regexp(r"^[A-Za-z0-9._-]*$", message="Letters, numbers, . _ - only.")])
    size_label = StringField("Size (e.g. Small, 12 cm)", validators=[Optional(), Length(max=60)])
    design_label = StringField("Design / pattern", validators=[Optional(), Length(max=80)])
    colour_id = SelectField("Colour", coerce=int, validators=[Optional()])
    finish_id = SelectField("Finish", coerce=int, validators=[Optional()])
    price = DecimalField("Price (₹)", places=2, validators=[DataRequired(message="Enter a price."),
                                                           NumberRange(min=1, max=10_000_000)])
    compare_at_price = DecimalField("Original price (₹, optional)", places=2,
                                    validators=[Optional(), NumberRange(min=1, max=10_000_000)])
    stock_qty = IntegerField("Stock quantity", validators=[DataRequired(message="Enter the stock quantity."),
                                                           NumberRange(min=0, max=100000)], default=0)
    track_inventory = BooleanField("Track stock for this item (untick for made-to-order)", default=True)

    def validate_compare_at_price(self, field):
        if field.data is not None and self.price.data is not None and field.data <= self.price.data:
            raise ValidationError("Original price must be higher than the selling price.")


class VariantForm(VariantFields, Form):
    title = StringField("Variant name", validators=[DataRequired(), Length(max=150)])
    low_stock_threshold = IntegerField("Low-stock alert at", validators=[Optional(), NumberRange(min=0, max=1000)],
                                       default=3)
    height_cm = _dim("Height (cm)")
    width_cm = _dim("Width (cm)")
    depth_cm = _dim("Depth (cm)")
    weight_g = IntegerField("Weight (grams)", validators=[Optional(), NumberRange(min=1, max=200000)])
    is_active = BooleanField("Available to buy", default=True)


class ProductForm(Form):
    name = StringField("Product name", validators=[DataRequired(), Length(min=3, max=150)])
    category_id = SelectField("Category", coerce=int, validators=[DataRequired(message="Choose a category.")])
    material_id = SelectField("Material", coerce=int, validators=[Optional()])
    technique_id = SelectField("Crafting technique", coerce=int, validators=[Optional()])
    manufacturing_type = SelectField("Made", choices=list(MANUFACTURING_TYPES), validators=[DataRequired()])
    description = TextAreaField("Description", validators=[DataRequired(), Length(min=20, max=5000)])
    height_cm = _dim("Height (cm)")
    width_cm = _dim("Width (cm)")
    depth_cm = _dim("Depth (cm)")
    weight_g = IntegerField("Weight (grams)", validators=[Optional(), NumberRange(min=1, max=200000)])
    is_customisable = BooleanField("Can be customised for the buyer")
    is_available = BooleanField("Listed for sale", default=True)


class NewProductForm(VariantFields, ProductForm):
    image = FileField("Main photo", validators=[FileRequired(message="Add at least one photo."),
                                                FileAllowed(["jpg", "jpeg", "png", "webp"], "Images only (JPG, PNG, WebP).")])


class ImageUploadForm(Form):
    image = FileField("Photo", validators=[FileRequired(message="Choose an image."),
                                           FileAllowed(["jpg", "jpeg", "png", "webp"], "Images only (JPG, PNG, WebP).")])
    alt_text = StringField("Describe the photo (for accessibility)", validators=[Optional(), Length(max=200)])


class SellerProfileForm(Form):
    store_name = StringField("Store / studio name", validators=[DataRequired(), Length(max=100)])
    phone = StringField("Business mobile number", validators=[DataRequired(), PHONE])
    city = StringField("City", validators=[DataRequired(), Length(max=80)])
    state = SelectField("State", choices=STATE_CHOICES, validators=[DataRequired(message="Select a state.")])
    description = TextAreaField("About your business", validators=[Optional(), Length(max=2000)])


class ItemStatusForm(Form):
    status = SelectField("Update status", validators=[DataRequired()])
    courier = StringField("Courier", validators=[Optional(), Length(max=80)])
    tracking_number = StringField("Tracking number", validators=[Optional(), Length(max=80)])


# ---- admin -------------------------------------------------------------------------------------
class ReasonForm(Form):
    reason = TextAreaField("Reason (shared with the seller)", validators=[DataRequired(), Length(min=5, max=500)])


class CategoryForm(Form):
    name = StringField("Name", validators=[DataRequired(), Length(max=100)])
    parent_id = SelectField("Parent category", coerce=int, validators=[Optional()])
    description = StringField("Short description", validators=[Optional(), Length(max=300)])
    sort_order = IntegerField("Sort order", validators=[Optional(), NumberRange(min=0, max=10000)], default=0)
    is_active = BooleanField("Active", default=True)


class AttributeForm(Form):
    type = SelectField("Type", choices=[(t, t.capitalize()) for t in ATTRIBUTE_TYPES], validators=[DataRequired()])
    name = StringField("Name", validators=[DataRequired(), Length(max=80)])
    hex = StringField("Colour swatch (hex, colours only)",
                      validators=[Optional(), Regexp(r"^#[0-9a-fA-F]{6}$", message="Use a hex colour like #B5532F.")])
    sort_order = IntegerField("Sort order", validators=[Optional(), NumberRange(min=0, max=10000)], default=0)
    is_active = BooleanField("Active", default=True)
