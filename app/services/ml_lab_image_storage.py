import os
import uuid
from pathlib import Path
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
MODEL_SIZE = (224, 224)
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


class ImageValidationError(ValueError):
    pass


def _root():
    root = Path(os.getenv("ML_LAB_TEMP_DIR", "/tmp/ai-model-lab")).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_path(key):
    root = _root()
    path = (root / key).resolve()
    if root not in path.parents:
        raise ImageValidationError("Invalid image storage key")
    return path


def process_and_store_image(file_stream, user_id, project_id):
    raw = file_stream.read(MAX_UPLOAD_BYTES + 1)
    if not raw:
        raise ImageValidationError("The uploaded image is empty")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ImageValidationError("Each image must be 8 MB or smaller")

    try:
        import io
        with Image.open(io.BytesIO(raw)) as source:
            if source.format not in ALLOWED_FORMATS:
                raise ImageValidationError("Use a JPG, PNG or WEBP image")
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise ImageValidationError("Image dimensions are too large")
            source.verify()
        with Image.open(io.BytesIO(raw)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            original_width, original_height = image.size
            # Fit inside the model canvas without stretching or cropping.
            image.thumbnail(MODEL_SIZE, Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", MODEL_SIZE, (255, 255, 255))
            x = (MODEL_SIZE[0] - image.width) // 2
            y = (MODEL_SIZE[1] - image.height) // 2
            canvas.paste(image, (x, y))
            thumb = canvas.copy()
            thumb.thumbnail((256, 256), Image.Resampling.LANCZOS)
    except ImageValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ImageValidationError("This file is not a valid supported image")

    image_id = uuid.uuid4().hex
    prefix = f"users/{user_id}/projects/{project_id}"
    image_key = f"{prefix}/images/{image_id}.jpg"
    thumb_key = f"{prefix}/thumbnails/{image_id}.jpg"
    image_path = _safe_path(image_key)
    thumb_path = _safe_path(thumb_key)
    image_path.parent.mkdir(parents=True, exist_ok=True)
    thumb_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(image_path, format="JPEG", quality=88, optimize=True)
    thumb.save(thumb_path, format="JPEG", quality=82, optimize=True)
    return {
        "storage_key": image_key,
        "thumbnail_key": thumb_key,
        "width": MODEL_SIZE[0],
        "height": MODEL_SIZE[1],
        "file_size": image_path.stat().st_size,
        "original_width": original_width,
        "original_height": original_height,
    }


def open_image(key):
    return Image.open(_safe_path(key)).convert("RGB")


def delete_image_files(*keys):
    for key in keys:
        if key:
            try:
                _safe_path(key).unlink(missing_ok=True)
            except (OSError, ImageValidationError):
                pass


def delete_project_files(user_id, project_id):
    root = _root() / "users" / str(user_id) / "projects" / str(project_id)
    if root.exists():
        import shutil
        shutil.rmtree(root, ignore_errors=True)
