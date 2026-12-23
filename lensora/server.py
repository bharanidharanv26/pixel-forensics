import base64
import logging
from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import Literal

import numpy as np
from fastapi import FastAPI, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps, PngImagePlugin
from pillow_heif import register_heif_opener

from analysis import classify, evidence, verdict
from editing import edit
from phone import PhoneAccess

register_heif_opener()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
work = Lock()
phone = PhoneAccess()
MB = 1024**2
LIMIT = 25*MB
log = logging.getLogger("lensora")


@app.middleware("http")
async def limit(request: Request, call_next):
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if not size.isdigit() or int(size) > LIMIT + 2*MB:
            return JSONResponse({"detail": "Please choose an image under 25 MB."}, 413)
        if request.headers.get("x-lensora") != "studio":
            return JSONResponse({"detail": "Open the image in AI detector."}, 403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


def load(upload, scan=False):
    data = upload.file.read(LIMIT+1)
    if len(data) > LIMIT:
        raise HTTPException(413, "Please choose an image under 25 MB.")
    try:
        with Image.open(BytesIO(data), formats=("JPEG","PNG","WEBP","HEIF","AVIF")) as src:
            if min(src.size) < 32 or max(src.size) > 12000 or src.width*src.height > 25_000_000:
                raise HTTPException(422, "Use an image between 32 and 12,000 pixels per side, up to 25 megapixels. For a large phone photo, export a smaller copy.")
            if getattr(src, "is_animated", False):
                raise HTTPException(422, "Choose a still image instead of an animation.")
            src.load()
            metadata = evidence(data, src) if scan else None
            mode = "RGBA" if "A" in src.getbands() or "transparency" in src.info else "RGB"
            image = ImageOps.exif_transpose(src).convert(mode)
            image.info.clear()
            return image, metadata
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "Cannot read this image. Try a JPEG, PNG, WebP, HEIC or AVIF file.")


@app.post("/api/phone/{action}")
def phone_access(request: Request, action: Literal["status", "start", "stop"]):
    return phone.control(request, action)


@app.post("/api/analyze")
def analyze(file: UploadFile, scan: bool = Form(True)):
    with work:
        image, meta = load(file, scan)
        w, h = image.size
        rgb = image.convert("RGB")
        del image
        analysis = {}
        if scan:
            result = classify(rgb)
            kind, label, reason = verdict(meta, **result, size=(w,h))
            analysis = dict(**meta, **result, kind=kind, label=label, reason=reason)
        rgb.thumbnail((2048, 2048))
        buf = BytesIO()
        rgb.save(buf, "JPEG", quality=94)
        return dict(**analysis, width=w, height=h,
                    preview="data:image/jpeg;base64,"+base64.b64encode(buf.getvalue()).decode())


def read_mask(upload):
    if upload is None:
        return None
    try:
        with Image.open(BytesIO(upload.file.read(2*MB)),formats=["PNG"]) as m:
            if max(m.size)>2048:
                raise ValueError
            return np.asarray(m.convert("L"))
    except Exception:
        raise HTTPException(422, "Invalid selection. Clear it and try again.")


@app.post("/api/edit")
def process(file: UploadFile, mode: Literal["restore", "humanise"] = Form(),
            detail: int = Form(ge=0, le=100), lighting: int = Form(ge=0, le=100),
            color: int = Form(ge=0, le=100), face: int = Form(ge=0, le=100),
            mask: UploadFile | None = None, portrait_mask: UploadFile | None = None):
    with work:
        photo, _ = load(file)
        region = read_mask(mask)
        portrait = read_mask(portrait_mask)
        try:
            result = edit(photo, mode, detail, lighting, color, face, region, portrait)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        except Exception:
            log.exception("Edit failed")
            raise HTTPException(503, "Cannot apply the edit. Try a smaller selection.")
        info = PngImagePlugin.PngInfo()
        info.add_text("Software", f"AI detector: {mode}" + (" with inpainting" if mask else "")
                      + (" with portrait refinement" if face else ""))
        buf = BytesIO()
        result.save(buf, "PNG", pnginfo=info, compress_level=3)
        return Response(buf.getvalue(), media_type="image/png")


app.mount("/samples", StaticFiles(directory=Path(__file__).parent / "public/samples"))
site = Path(__file__).parent / "dist"
if site.exists():
    app.mount("/", StaticFiles(directory=site, html=True))
