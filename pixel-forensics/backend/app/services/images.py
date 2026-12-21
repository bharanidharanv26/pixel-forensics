import io
import re

import cv2
import numpy as np
from fastapi import HTTPException
from PIL import Image, ImageCms, ImageOps, PngImagePlugin

from app.core.config import MAX_BYTES, MAX_PIXELS

MIME = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
PngImagePlugin.MAX_TEXT_MEMORY = 4 * 1024**2
cv2.setNumThreads(2)


def filename(name):
    return (
        re.sub(r"[^\w .()-]", "_", re.split(r"[/\\]", name or "image")[-1])[-150:].strip(". ") or "image"
    )


def decode(raw, mime=None, mask=False):
    if len(raw) > MAX_BYTES and not mask:
        raise HTTPException(413, "Upload limit is 20 MiB")
    try:
        with Image.open(io.BytesIO(raw), formats=list(MIME)) as src:
            fmt = src.format
            if mime and mime != MIME[fmt]:
                raise ValueError()
            w, h = src.size
            if w * h > MAX_PIXELS or min(w, h) < 16 or max(w, h) > 10000:
                raise HTTPException(413, "Use 16–10,000 px per side and at most 12.5 MP")
            if getattr(src, "n_frames", 1) != 1 or src.mode.startswith(("I", "F")):
                raise ValueError()
            if fmt == "PNG" and (raw[24] == 16 or b"IEND" not in raw[-32:]):
                raise ValueError()
            if fmt == "JPEG" and b"\xff\xd9" not in raw[-65536:]:
                raise ValueError()
            if fmt == "WEBP" and int.from_bytes(raw[4:8], "little") + 8 > len(raw):
                raise ValueError()
            src.verify()
        with Image.open(io.BytesIO(raw), formats=[fmt]) as src:
            im = ImageOps.exif_transpose(src)
            alpha = (
                im.convert("RGBA").getchannel("A")
                if "A" in im.getbands() or "transparency" in im.info
                else None
            )
            profile = im.info.get("icc_profile")
            if profile and not mask:
                im = ImageCms.profileToProfile(
                    im.convert("RGB") if im.mode not in ("CMYK", "L") else im,
                    io.BytesIO(profile),
                    ImageCms.createProfile("sRGB"),
                    outputMode="RGB",
                )
            rgb = np.array(im.convert("RGB"))
            return rgb, alpha, fmt
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "Invalid, unsupported or corrupt JPEG, PNG or WebP") from None


def encode(rgb, alpha=None, fmt="PNG", note=None):
    im = Image.fromarray(rgb)
    kwargs = {}
    if alpha is not None:
        im.putalpha(alpha)
        if fmt == "JPEG":
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=alpha)
            im = bg
    if note:
        if fmt == "PNG":
            meta = PngImagePlugin.PngInfo()
            meta.add_itxt("Description", note)
            kwargs["pnginfo"] = meta
        else:
            exif = Image.Exif()
            exif[270] = note
            kwargs["exif"] = exif
    buf = io.BytesIO()
    im.save(buf, format=fmt, quality=96, subsampling=0, exact=True, **kwargs)
    return buf.getvalue()


def resize(im, side=1280):
    h, w = im.shape[:2]
    if max(h, w) <= side:
        return im
    return cv2.resize(
        im,
        (max(1, round(w * side / max(h, w))), max(1, round(h * side / max(h, w)))),
        interpolation=cv2.INTER_AREA,
    )


def gray(rgb):
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
