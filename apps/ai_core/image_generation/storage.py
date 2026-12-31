"""Owner-only, marked PNGs in private persistent object storage."""
from __future__ import annotations

from io import BytesIO
import hashlib

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from PIL import Image, ImageDraw
from PIL.PngImagePlugin import PngInfo

from config.image_storage import MAX_PRESIGNED_URL_TTL_SECONDS

from .providers import validate_png


# Saving through Pillow drops the provider's C2PA/XMP data, so every generated
# image gets its own machine-readable mark (IPTC Digital Source Type in XMP).
AI_SOURCE_TYPE = "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"
AI_XMP = (
    '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>'
    '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
    '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
    '<rdf:Description rdf:about="" xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/" '
    f'Iptc4xmpExt:DigitalSourceType="{AI_SOURCE_TYPE}"/>'
    '</rdf:RDF></x:xmpmeta><?xpacket end="r"?>'
)


def durable_storage_ready():
    config = getattr(settings, "STORAGES", {}).get("ai_images")
    if not isinstance(config, dict) or config.get("BACKEND") != "storages.backends.s3.S3Storage":
        return False
    options = config.get("OPTIONS", {})
    return bool(
        isinstance(options, dict)
        and options.get("bucket_name")
        and options.get("querystring_auth") is True
        and options.get("default_acl") in (None, "private")
        and not options.get("custom_domain")
        # R2 rejects legacy SigV2 presigned URLs; never report such a config as ready.
        and options.get("signature_version") == "s3v4"
        and type(options.get("querystring_expire")) is int
        and 1 <= options["querystring_expire"] <= MAX_PRESIGNED_URL_TTL_SECONDS
    )


def image_storage():
    if "ai_images" not in getattr(settings, "STORAGES", {}):
        raise ValueError("image storage not configured")
    return storages["ai_images"]


def label_png(content: bytes, *, mock: bool = False) -> bytes:
    """Visible AI label in every PNG; machine-readable mark unless it is a mock."""
    validate_png(content)
    with Image.open(BytesIO(content)) as image:
        canvas = image.convert("RGBA")
    draw = ImageDraw.Draw(canvas, "RGBA")
    label = "AI MOCK" if mock else "AI GENERATED"
    if canvas.width < 160:
        label = "AI"
    box = draw.textbbox((0, 0), label)
    text_w, text_h = box[2] - box[0], box[3] - box[1]
    pad = max(3, min(12, canvas.width // 100))
    h = text_h + pad * 2
    w = text_w + pad * 2
    x, y = max(0, canvas.width - w), max(0, canvas.height - h)
    draw.rectangle((x, y, canvas.width, canvas.height), fill=(0, 0, 0, 190))
    draw.text((x + pad, y + pad - box[1]), label, fill=(255, 255, 255, 255))
    result = BytesIO()
    info = PngInfo()
    if not mock:
        info.add_itxt("XML:com.adobe.xmp", AI_XMP)
    canvas.save(result, format="PNG", pnginfo=info)
    return validate_png(result.getvalue())


def store_image(*, job, content: bytes):
    labeled = label_png(content, mock=job.provider == "mock")
    key = "ai-generated/{}/{}.png".format(job.owner_id, job.pk.hex)
    storage = image_storage()
    name = storage.save(key, ContentFile(labeled, name=key))
    if name != key:
        storage.delete(name)
        raise ValueError("unexpected image storage path")
    return name, hashlib.sha256(labeled).hexdigest()


def image_url(key: str):
    return image_storage().url(key)
