import hashlib
import io
import re

from PIL import ExifTags, Image, JpegImagePlugin

from app.services.images import MIME

from .watermark import verify

SOURCE_TYPES = {
    "trainedalgorithmicmedia": "generated",
    "compositewithtrainedalgorithmicmedia": "composite",
    "compositesynthetic": "composite",
}
AI_TERMS = {
    "stable diffusion": "Stable Diffusion",
    "midjourney": "Midjourney",
    "dall-e": "DALL-E",
    "dall·e": "DALL·E",
    "comfyui": "ComfyUI",
    "adobe firefly": "Adobe Firefly",
    "negative prompt:": "Negative prompt:",
    "trainedalgorithmicmedia": "trainedAlgorithmicMedia",
    "compositewithtrainedalgorithmicmedia": "compositeWithTrainedAlgorithmicMedia",
    "compositesynthetic": "compositeSynthetic",
}


def clean(value):
    return str(value).replace("\x00", "")[:512]


def short_text(value):
    if not isinstance(value, str):
        return ""
    text = " ".join(clean(value).split())
    return text if len(text) <= 120 else text[:117] + "…"


def action_records(manifest):
    actions, ai_actions = [], []
    for assertion in manifest.get("assertions", []):
        if not assertion.get("label", "").startswith("c2pa.actions"):
            continue
        for item in assertion.get("data", {}).get("actions", []):
            if len(actions) == 50:
                return actions, ai_actions
            action = clean(item.get("action", ""))
            source = clean(item.get("digitalSourceType", ""))
            actions.append(f"{action} {source}".strip())
            token = source.rstrip("/").rsplit("/", 1)[-1].lower()
            if token not in SOURCE_TYPES:
                continue
            agent = item.get("softwareAgent", "")
            if isinstance(agent, dict):
                agent = agent.get("name")
            # Only quote descriptions belonging to this specific AI-tagged action.
            description = short_text(item.get("description"))
            changes = item.get("changes")
            if not description and isinstance(changes, list):
                for region in changes:
                    if isinstance(region, dict):
                        description = short_text(region.get("description"))
                        if description:
                            break
            ai_actions.append(
                {
                    "action": action,
                    "source_type": token,
                    "software": short_text(agent),
                    "description": description,
                }
            )
    return actions, ai_actions


def marker_fields(meta, xmp, details):
    # Keep the exact field behind each match. A mention in editable text has
    # different evidentiary weight from a signed creation or editing action.
    fields = {**meta, "XMP": xmp, "C2PA": " ".join(details.get("actions", []))}
    matches = {}
    for key, value in fields.items():
        text = str(value).lower()
        for term in AI_TERMS:
            if term == "trainedalgorithmicmedia":
                found = re.search(r"(?<![a-z])trainedalgorithmicmedia\b", text)
            else:
                found = term in text
            if found:
                matches.setdefault(term, []).append(key)
    return matches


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
            actions, ai_actions = action_records(manifest)
            details = {
                "validation": state,
                "issuer": clean(manifest.get("signature_info", {}).get("issuer", "Unknown")),
                "actions": actions[:50],
                "ai_actions": ai_actions,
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
    matches = marker_fields(meta, xmp, details)
    details.update(
        declared_ai=bool(matches),
        markers=list(matches),
        marker_fields=matches,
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
