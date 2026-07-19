import uuid

import cloudinary
import cloudinary.uploader

from app.config import CLOUDINARY_URL

_configured = False


def _ensure_configured():
    global _configured
    if _configured:
        return
    # cloudinary reads CLOUDINARY_URL from env automatically, but we
    # call config() explicitly so a missing/blank URL fails loudly.
    cloudinary.config(cloudinary_url=CLOUDINARY_URL)
    _configured = True


def upload_image(file_bytes: bytes, folder: str = "greenhouse") -> str:
    """Uploads raw image bytes to Cloudinary and returns the secure URL."""
    _ensure_configured()
    result = cloudinary.uploader.upload(
        file_bytes,
        folder=folder,
        public_id=str(uuid.uuid4()),
        resource_type="image",
    )
    return result["secure_url"]
