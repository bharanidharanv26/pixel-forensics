import hashlib
import io

from PIL import ExifTags, Image, JpegImagePlugin

from app.services.images import MIME

from .watermark import verify


def clean(value):
    return str(value).replace("\x00", "")[:512]


def credentials(raw, mime):
    try:
        import c2pa
    except (ImportError, OSError):
        return "Verification unsupported", {}
    try:
        with (
            c2pa.Settings.from_dict(
                {
                    "verify": {
                        "remote_manifest_fetch": False,
                        "fetch_ocsp": False,
                        "verify_after_reading": True,
                    }
                }
            ) as settings,
            c2pa.Context(settings) as context,
            c2pa.Reader(mime, io.BytesIO(raw), context=context) as reader,
        ):
            state = reader.get_validation_state()
            manifest = reader.get_active_manifest() or {}
            actions = []
            for assertion in manifest.get("assertions", []):
                if assertion.get("label", "").startswith("c2pa.actions"):
                    for a in assertion.get("data", {}).get("actions", [])[:50]:
                        actions.append(
                            clean(a.get("action", "")) + " " + clean(a.get("digitalSourceType", ""))
                        )
            details = {
                "validation": state,
                "issuer": clean(manifest.get("signature_info", {}).get("issuer", "Unknown")),
                "actions": actions[:50],
            }
            return {
                "Valid": "Credential valid · trust unconfirmed",
                "Trusted": "Credential valid · trusted",
                "Invalid": "Credential invalid",
            }.get(state, "Verification inconclusive"), details
    except c2pa.C2paError.ManifestNotFound:
        return "Provenance unavailable", {}
    except Exception:
        return "Verification inconclusive", {}


def inspect(raw, verify_google=False):
    with Image.open(io.BytesIO(raw)) as im:
        meta = {
            "Format": im.format,
            "Encoded dimensions": f"{im.width} × {im.height}",
            "SHA-256": hashlib.sha256(raw).hexdigest(),
            "Compression": {"PNG": "DEFLATE", "JPEG": "JPEG DCT", "WEBP": "WebP"}[im.format],
        }
        if im.format == "JPEG":
            meta["Subsampling"] = {0: "4:4:4", 1: "4:2:2", 2: "4:2:0"}.get(
                JpegImagePlugin.get_sampling(im), "Other"
            )
        tags = im.getexif()
        for block in [tags, tags.get_ifd(34665) if 34665 in tags else {}]:
            for key, val in block.items():
                label = ExifTags.TAGS.get(key)
                if label in {
                    "Make",
                    "Model",
                    "Software",
                    "DateTimeOriginal",
                    "DateTime",
                    "Orientation",
                    "ExposureTime",
                    "FNumber",
                    "ISOSpeedRatings",
                    "LensModel",
                    "ImageDescription",
                    "Copyright",
                }:
                    meta[label] = clean(val)
        for key in ("Software", "Description", "parameters", "prompt", "workflow"):
            if key in im.info:
                meta[key] = clean(im.info[key])
        xmp = (
            clean(im.info.get("xmp", ""))
            if not isinstance(im.info.get("xmp"), bytes)
            else im.info["xmp"].decode(errors="ignore")
        )
        status, details = credentials(raw, MIME[im.format])
    text = (str(meta) + str(details.get("actions", "")) + xmp).lower()
    markers = [
        s
        for s in (
            "trainedalgorithmicmedia",
            "compositesynthetic",
            "stable diffusion",
            "midjourney",
            "dall-e",
            "comfyui",
            "adobe firefly",
            "negative prompt:",
        )
        if s in text
    ]
    details.update(
        declared_ai=bool(markers),
        markers=markers,
        metadata_status="Provenance detected"
        if len(meta) > 4 + int(im.format == "JPEG") or details or xmp
        else "Provenance unavailable",
        note="Embedded C2PA only. Offline checks do not establish real-world truth. A Google verification result applies only to supported Google watermarks. Absence of a marker is inconclusive.",
    )
    return dict(
        metadata=meta,
        c2pa_status=status,
        watermark_verification_status=verify(raw, verify_google),
        verification_details=details,
    )
