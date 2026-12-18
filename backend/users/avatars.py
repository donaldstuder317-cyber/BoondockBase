"""Profile photos: validate, square-crop and RE-ENCODE every upload.

The file that gets stored is a brand-new 256x256 JPEG that this code produced, never the bytes the
user sent. That removes EXIF (GPS) data, embedded scripts and "polyglot" files, and it makes the
served file a known type.
"""

from io import BytesIO

from django.conf import settings
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_PIXELS = 12_000_000  # refuse "decompression bombs": a tiny file that expands to gigabytes of pixels
AVATAR_SIZE = 256
BACKGROUND = (241, 237, 224)  # the app's cream, shown behind transparent PNGs


class AvatarError(ValueError):
    """A problem with the uploaded image, worded for the person who uploaded it."""


def process_avatar(upload):
    """Return the bytes of a clean 256x256 JPEG made from `upload`, or raise AvatarError."""
    if upload.size > settings.AVATAR_MAX_UPLOAD_BYTES:
        raise AvatarError("Image is too large (5 MB maximum)")
    try:
        with Image.open(upload) as image:
            if image.format not in ALLOWED_FORMATS:  # decided by the file's content, not its name
                raise AvatarError("Use a JPEG, PNG or WebP image")
            width, height = image.size  # known from the header, before any pixels are decoded
            if width * height > MAX_PIXELS:
                raise AvatarError("Image dimensions are too large")
            if image.format == "JPEG":
                image.draft("RGB", (AVATAR_SIZE * 2, AVATAR_SIZE * 2))  # decode at reduced size: far less memory
            image.load()  # decode now, so a truncated or corrupt file fails here
            image = ImageOps.exif_transpose(image)  # honour the camera's rotation before the EXIF is dropped
            if image.mode in ("RGBA", "LA", "P"):
                rgba = image.convert("RGBA")
                flat = Image.new("RGB", rgba.size, BACKGROUND)
                flat.paste(rgba, mask=rgba.getchannel("A"))
                image = flat
            else:
                image = image.convert("RGB")
            image = ImageOps.fit(image, (AVATAR_SIZE, AVATAR_SIZE), Image.Resampling.LANCZOS)
    except AvatarError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise AvatarError("That file isn't a valid image") from None
    output = BytesIO()
    image.save(output, "JPEG", quality=85, optimize=True)  # a fresh file: no metadata is carried over
    return output.getvalue()
