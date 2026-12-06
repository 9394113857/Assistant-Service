import io
import ipaddress
import socket
import time
import uuid
from urllib.parse import urlparse, unquote, urljoin
from html.parser import HTMLParser

import urllib3

from PIL import Image, ImageOps, UnidentifiedImageError

from app.services.ml_lab_storage import (
    download_bytes,
    delete_objects,
    delete_prefix,
    upload_bytes,
)

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_IMAGE_FETCH_SECONDS = 20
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



class _ImageMetadataParser(HTMLParser):
    """Collect only standard social-preview metadata and a small img fallback list."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.candidates = []

    def handle_starttag(self, tag, attrs):
        values = {key.lower(): value for key, value in attrs if key and value}
        if tag.lower() == "meta":
            key = (values.get("property") or values.get("name") or "").lower()
            if key in {"og:image", "og:image:secure_url", "twitter:image", "twitter:image:src"}:
                self.candidates.append(values.get("content"))
        elif tag.lower() == "img" and len(self.candidates) < 8:
            self.candidates.append(values.get("src") or values.get("data-src"))


def _validated_https_url(url):
    if not isinstance(url, str) or not url.strip() or len(url) > 2048:
        raise ImageValidationError("Enter a valid HTTPS webpage or image URL")
    try:
        parsed = urlparse(url.strip())
        port = parsed.port
    except ValueError as exc:
        raise ImageValidationError("Enter a valid HTTPS webpage or image URL") from exc
    if (
        parsed.scheme.lower() != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or port not in (None, 443)
    ):
        raise ImageValidationError("Use a public HTTPS webpage or image URL")
    hostname = parsed.hostname.rstrip(".")
    if hostname.lower() in {"localhost", "localhost.localdomain"}:
        raise ImageValidationError("This website host is not allowed")
    try:
        addresses = {
            item[4][0]
            for item in socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
        }
        approved = sorted(
            address for address in addresses if ipaddress.ip_address(address).is_global
        )
    except (OSError, ValueError) as exc:
        raise ImageValidationError("The website host could not be reached safely") from exc
    if not approved or len(approved) != len(addresses):
        raise ImageValidationError("This website is not publicly accessible")
    return parsed, hostname, approved[0]


def _fetch_public_https_resource(url, accept, max_bytes, deadline):
    """Fetch a bounded HTTPS resource after DNS validation and IP pinning."""
    parsed, hostname, approved_ip = _validated_https_url(url)
    request_target = parsed.path or "/"
    if parsed.query:
        request_target = f"{request_target}?{parsed.query}"
    pool = None
    response = None
    try:
        pool = urllib3.HTTPSConnectionPool(
            host=approved_ip,
            port=443,
            server_hostname=hostname,
            assert_hostname=hostname,
            cert_reqs="CERT_REQUIRED",
            timeout=urllib3.Timeout(connect=4, read=10),
            maxsize=1,
            block=True,
        )
        response = pool.urlopen(
            "GET",
            request_target,
            headers={
                "Host": hostname,
                "User-Agent": "AssistantService-ImageImporter/1.0",
                "Accept": accept,
            },
            preload_content=False,
            redirect=False,
            retries=False,
        )
        if 300 <= response.status < 400:
            raise ImageValidationError(
                "This URL redirects to another address. Paste the final HTTPS URL instead."
            )
        if response.status < 200 or response.status >= 300:
            raise ImageValidationError("The webpage or image could not be downloaded")
        content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        length = response.headers.get("Content-Length")
        try:
            if length and int(length) > max_bytes:
                raise ImageValidationError(
                    "The webpage is too large to inspect" if max_bytes < MAX_UPLOAD_BYTES
                    else "The image URL must be 8 MB or smaller"
                )
        except ValueError:
            raise ImageValidationError("The server returned an invalid content length")
        chunks = []
        total = 0
        for chunk in response.stream(64 * 1024):
            if time.monotonic() >= deadline:
                raise ImageValidationError("The download took too long; try another URL")
            if not chunk:
                continue
            total += len(chunk)
            if total > max_bytes:
                raise ImageValidationError(
                    "The webpage is too large to inspect" if max_bytes < MAX_UPLOAD_BYTES
                    else "The image URL must be 8 MB or smaller"
                )
            chunks.append(chunk)
        return b"".join(chunks), content_type, parsed
    except ImageValidationError:
        raise
    except (urllib3.exceptions.HTTPError, ValueError) as exc:
        raise ImageValidationError("The webpage or image could not be downloaded") from exc
    finally:
        if response is not None:
            response.release_conn()
        if pool is not None:
            pool.close()


def fetch_image_bytes_from_url(url):
    """Fetch a direct image or extract one from a public webpage without storing it."""
    deadline = time.monotonic() + MAX_IMAGE_FETCH_SECONDS
    raw, content_type, parsed = _fetch_public_https_resource(
        url,
        "image/jpeg,image/png,image/webp,text/html",
        MAX_UPLOAD_BYTES,
        deadline,
    )
    filename_url = parsed

    if content_type in {"text/html", "application/xhtml+xml"}:
        if len(raw) > 1024 * 1024:
            raise ImageValidationError("This webpage is too large to inspect safely")
        parser = _ImageMetadataParser()
        try:
            parser.feed(raw.decode("utf-8", errors="replace"))
            parser.close()
        except Exception as exc:
            raise ImageValidationError("The webpage could not be inspected for an image") from exc
        candidates = []
        for candidate in parser.candidates:
            if not candidate:
                continue
            resolved = urljoin(url, candidate.strip())
            if resolved not in candidates:
                candidates.append(resolved)
            if len(candidates) >= 8:
                break
        if not candidates:
            raise ImageValidationError(
                "No image was detected on this webpage. Paste a direct JPG, PNG or WEBP image URL."
            )
        last_error = None
        for candidate in candidates:
            if time.monotonic() >= deadline:
                break
            try:
                image_raw, image_type, image_parsed = _fetch_public_https_resource(
                    candidate,
                    "image/jpeg,image/png,image/webp",
                    MAX_UPLOAD_BYTES,
                    deadline,
                )
                if image_type not in {"image/jpeg", "image/png", "image/webp"}:
                    raise ImageValidationError(
                        "The webpage image is not a supported JPG, PNG or WEBP file"
                    )
                raw = image_raw
                filename_url = image_parsed
                break
            except ImageValidationError as exc:
                last_error = exc
        else:
            if last_error:
                raise ImageValidationError(
                    "A webpage image was detected, but it could not be imported safely. "
                    "Try its direct HTTPS image URL instead."
                ) from last_error
            raise ImageValidationError(
                "No usable image was found before the import timed out. Try a direct image URL."
            )
    elif content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise ImageValidationError(
            "This URL is neither a supported image nor a readable webpage. "
            "Use a public HTTPS page or JPG, PNG or WEBP image."
        )

    filename = unquote(filename_url.path.rsplit("/", 1)[-1]) or "web-image"
    return raw, filename[:255]



def make_prediction_preview(raw):
    """Return the same oriented, padded 224x224 image shape used for prediction."""
    try:
        with Image.open(io.BytesIO(raw)) as source:
            if source.format not in ALLOWED_FORMATS:
                raise ImageValidationError("Use a JPG, PNG or WEBP image")
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise ImageValidationError("Image dimensions are too large")
            source.verify()
        with Image.open(io.BytesIO(raw)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail(MODEL_SIZE, Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", MODEL_SIZE, (255, 255, 255))
            canvas.paste(image, ((MODEL_SIZE[0] - image.width) // 2,
                                 (MODEL_SIZE[1] - image.height) // 2))
            output = io.BytesIO()
            canvas.save(output, format="JPEG", quality=88, optimize=True)
            return output.getvalue()
    except ImageValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError,
            Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ImageValidationError("This URL did not provide a valid JPG, PNG or WEBP image")

def fetch_and_process_image_url(url, user_id, project_id):
    """Import a direct image URL or extract a safe image from a public webpage."""
    raw, filename = fetch_image_bytes_from_url(url)
    processed = process_and_store_image(io.BytesIO(raw), user_id, project_id)
    return processed, filename

def open_image(key):
    raw = download_bytes(key)
    return Image.open(io.BytesIO(raw)).convert("RGB")


def delete_image_files(*keys):
    delete_objects(*keys)


def delete_project_files(user_id, project_id):
    delete_prefix(f"users/{user_id}/projects/{project_id}")
