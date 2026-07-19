import uuid
from urllib.parse import urlparse

import cloudinary
import cloudinary.uploader

from app.config import CLOUDINARY_URL

_configured = False


def _ensure_configured():
    global _configured
    if _configured:
        return
    # cloudinary.config(cloudinary_url=...) does NOT parse the URL the
    # way the SDK does when reading it from the CLOUDINARY_URL env var,
    # so we parse it ourselves and pass the parts explicitly.
    parsed = urlparse(CLOUDINARY_URL)
    cloudinary.config(
        cloud_name=parsed.hostname,
        api_key=parsed.username,
        api_secret=parsed.password,
    )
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
