import os

from django.core.exceptions import ValidationError

MAX_IMAGE_BYTES = 5 * 1024 * 1024
VALID_EXTENSIONS = ['.png', '.jpg', '.jpeg', '.webp']


def allow_only_images_validator(value):
    """Extension, size and real-image check (Pillow decodes the header)."""
    ext = os.path.splitext(value.name)[1].lower()
    if ext not in VALID_EXTENSIONS:
        raise ValidationError('Unsupported file extension. Allowed extensions: ' + ', '.join(VALID_EXTENSIONS))
    if getattr(value, 'size', 0) > MAX_IMAGE_BYTES:
        raise ValidationError('Image is too large (max 5 MB).')
    try:
        from PIL import Image
        pos = value.tell() if hasattr(value, 'tell') else 0
        value.seek(0)
        Image.open(value).verify()
        value.seek(pos if pos else 0)
    except ValidationError:
        raise
    except Exception:
        raise ValidationError('The file is not a valid image.')
