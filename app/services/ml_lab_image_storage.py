import io
import ipaddress
import socket
import uuid
from urllib.parse import urlparse, unquote

import requests

from PIL import Image, ImageOps, UnidentifiedImageError

from app.services.ml_lab_storage import (
    download_bytes,
    delete_objects,
    delete_prefix,
    upload_bytes,
)

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
MODEL_SIZE = (224, 224)
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


class ImageValidationError(ValueError):
    pass


def process_and_store_image(file_stream, user_id, project_id):
    raw = file_stream.read(MAX_UPLOAD_BYTES + 1)
    if not raw:
        raise ImageValidationError("The uploaded image is empty")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ImageValidationError("Each image must be 8 MB or smaller")

    try:
        with Image.open(io.BytesIO(raw)) as source:
            if source.format not in ALLOWED_FORMATS:
                raise ImageValidationError("Use a JPG, PNG or WEBP image")
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise ImageValidationError("Image dimensions are too large")
            source.verify()
        with Image.open(io.BytesIO(raw)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            original_width, original_height = image.size
            image.thumbnail(MODEL_SIZE, Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", MODEL_SIZE, (255, 255, 255))
            x = (MODEL_SIZE[0] - image.width) // 2
            y = (MODEL_SIZE[1] - image.height) // 2
            canvas.paste(image, (x, y))
            thumb = canvas.copy()
            thumb.thumbnail((256, 256), Image.Resampling.LANCZOS)
    except ImageValidationError:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        raise ImageValidationError("This file is not a valid supported image")

    image_id = uuid.uuid4().hex
    prefix = f"users/{user_id}/projects/{project_id}"
    image_key = f"{prefix}/images/{image_id}.jpg"
    thumb_key = f"{prefix}/thumbnails/{image_id}.jpg"

    image_buffer = io.BytesIO()
    thumb_buffer = io.BytesIO()
    canvas.save(image_buffer, format="JPEG", quality=88, optimize=True)
    thumb.save(thumb_buffer, format="JPEG", quality=82, optimize=True)
    image_bytes = image_buffer.getvalue()
    thumb_bytes = thumb_buffer.getvalue()

    # Upload the normalized image first; if the thumbnail upload fails,
    # remove the original object to avoid leaving an orphan.
    upload_bytes(image_key, image_bytes, "image/jpeg")
    try:
        upload_bytes(thumb_key, thumb_bytes, "image/jpeg")
    except Exception:
        delete_objects(image_key)
        raise

    return {
        "storage_key": image_key,
        "thumbnail_key": thumb_key,
        "width": MODEL_SIZE[0],
        "height": MODEL_SIZE[1],
        "file_size": len(image_bytes),
        "original_width": original_width,
        "original_height": original_height,
    }



def fetch_and_process_image_url(url, user_id, project_id):
    """Fetch one public direct-image URL, then reuse the normal image pipeline."""
    if not isinstance(url, str) or len(url) > 2048:
        raise ImageValidationError("Enter a valid image URL")
    parsed = urlparse(url.strip())
    try:
        port = parsed.port
    except ValueError as exc:
        raise ImageValidationError("Enter a valid HTTPS image URL") from exc
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or port not in (None, 443):
        raise ImageValidationError("Use a public HTTPS image URL")
    hostname = parsed.hostname.rstrip(".")
    if hostname.lower() in {"localhost", "localhost.localdomain"}:
        raise ImageValidationError("This image host is not allowed")
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)}
    except OSError:
        raise ImageValidationError("The image host could not be reached")
    if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ImageValidationError("This image host is not publicly accessible")

    try:
        response = requests.get(
            url.strip(),
            headers={"User-Agent": "AssistantService-ImageImporter/1.0", "Accept": "image/jpeg,image/png,image/webp"},
            timeout=(4, 10),
            stream=True,
            allow_redirects=False,
        )
        if response.status_code in (301, 302, 303, 307, 308):
            raise ImageValidationError("Redirected image URLs are not accepted; paste the final image URL")
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type not in {"image/jpeg", "image/png", "image/webp"}:
            raise ImageValidationError("The URL must point directly to a JPG, PNG or WEBP image")
        length = response.headers.get("Content-Length")
        if length and int(length) > MAX_UPLOAD_BYTES:
            raise ImageValidationError("The image URL must be 8 MB or smaller")
        chunks = []
        total = 0
        for chunk in response.iter_content(chunk_size=64 * 1024):
            if not chunk:
                continue
            total += len(chunk)
            if total > MAX_UPLOAD_BYTES:
                raise ImageValidationError("The image URL must be 8 MB or smaller")
            chunks.append(chunk)
        raw = b"".join(chunks)
    except ImageValidationError:
        raise
    except (requests.RequestException, ValueError) as exc:
        raise ImageValidationError("The image URL could not be downloaded") from exc
    finally:
        if "response" in locals():
            response.close()

    processed = process_and_store_image(io.BytesIO(raw), user_id, project_id)
    filename = unquote(parsed.path.rsplit("/", 1)[-1]) or "web-image"
    return processed, filename[:255]

def open_image(key):
    raw = download_bytes(key)
    return Image.open(io.BytesIO(raw)).convert("RGB")


def delete_image_files(*keys):
    delete_objects(*keys)


def delete_project_files(user_id, project_id):
    delete_prefix(f"users/{user_id}/projects/{project_id}")
