"""Validated image uploads: real image check (Pillow), size/pixel limits, EXIF stripped, random filenames."""
import os
import secrets

from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
MAX_EDGE = 1600


class UploadError(ValueError):
    pass


def save_product_image(file_storage, subfolder="products"):
    """Validate and store an uploaded image. Returns the path relative to /static (e.g. 'uploads/products/ab12.jpg')."""
    if not file_storage or not file_storage.filename:
        raise UploadError("Please choose an image file.")
    Image.MAX_IMAGE_PIXELS = current_app.config["MAX_IMAGE_PIXELS"]
    try:
        img = Image.open(file_storage.stream)
        img.verify()  # detects truncated/corrupt files
        file_storage.stream.seek(0)
        img = Image.open(file_storage.stream)
        fmt = img.format
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError):
        raise UploadError("That file is not a valid image (use JPG, PNG or WebP).") from None
    if fmt not in ALLOWED_FORMATS:
        raise UploadError("Unsupported image type. Please upload a JPG, PNG or WebP file.")

    img = ImageOps.exif_transpose(img)  # honour camera rotation, then drop all metadata on save
    img.thumbnail((MAX_EDGE, MAX_EDGE))
    if fmt == "PNG" and img.mode in ("RGBA", "LA", "P"):
        ext, save_kwargs = "png", {"optimize": True}
    else:
        img = img.convert("RGB")
        ext, save_kwargs = "jpg", {"quality": 86, "optimize": True, "progressive": True}
    name = f"{secrets.token_hex(12)}.{ext}"
    folder = os.path.join(current_app.config["UPLOAD_FOLDER"], subfolder)
    os.makedirs(folder, exist_ok=True)
    img.save(os.path.join(folder, name), **save_kwargs)
    return f"uploads/{subfolder}/{name}"


def delete_image_file(rel_path):
    """Delete a previously uploaded file (only inside the upload folder)."""
    if not rel_path or not rel_path.startswith("uploads/"):
        return  # demo/static assets are never deleted
    root = os.path.realpath(current_app.config["UPLOAD_FOLDER"])
    target = os.path.realpath(os.path.join(current_app.static_folder, rel_path))
    if target.startswith(root + os.sep) and os.path.isfile(target):
        os.remove(target)
