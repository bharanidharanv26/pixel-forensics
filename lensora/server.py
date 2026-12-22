import base64
import logging
import os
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
import truthscan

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


def desktop(request):
    return (request.client.host in {"127.0.0.1", "::1"} and
            request.url.hostname in {"127.0.0.1", "localhost", "::1"})


@app.post("/api/truthscan")
def second_opinion(request: Request, file: UploadFile, consent: bool = Form(False)):
    key = os.environ.get("TRUTHSCAN_API_KEY")
    if not desktop(request) or not consent or not key:
        raise HTTPException(403, "A configured desktop and your confirmation are required.")
    data = file.file.read(10*MB+1)
    if not 1024 <= len(data) <= 10*MB:
        raise HTTPException(422, "TruthScan accepts files between 1 KB and 10 MB.")
    file.file.seek(0)
    with work:
        load(file)
        with Image.open(BytesIO(data)) as src:
            extension = {"JPEG":"jpg","PNG":"png","WEBP":"webp","HEIF":"heif","AVIF":"avif"}[src.format]
    mime = "image/jpeg" if extension == "jpg" else "image/" + extension
    return truthscan.scan(data, extension, mime, key)


@app.post("/api/analyze")
def analyze(request: Request, file: UploadFile, scan: bool = Form(True)):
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
            analysis["canCompare"] = desktop(request) and bool(os.environ.get("TRUTHSCAN_API_KEY"))
        rgb.thumbnail((2048, 2048))
        buf = BytesIO()
        rgb.save(buf, "JPEG", quality=94)
        return dict(**analysis, width=w, height=h,
                    preview="data:image/jpeg;base64,"+base64.b64encode(buf.getvalue()).decode())


@app.post("/api/edit")
def process(file: UploadFile, mode: Literal["restore", "humanise"] = Form(),
            detail: int = Form(ge=0, le=100), lighting: int = Form(ge=0, le=100),
            color: int = Form(ge=0, le=100), face: int = Form(ge=0, le=100),
            mask: UploadFile | None = None):
    with work:
        photo, _ = load(file)
        region = None
        if mask:
            try:
                with Image.open(BytesIO(mask.file.read(2*MB)), formats=["PNG"]) as m:
                    if max(m.size) > 2048:
                        raise ValueError
                    region = np.asarray(m.convert("L"))
            except Exception:
                raise HTTPException(422, "Invalid selection. Clear it and try again.")
        try:
            result, count = edit(photo, mode, detail, lighting, color, face, region)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        except Exception:
            log.exception("Edit failed")
            raise HTTPException(503, "Cannot apply the edit. Check the installed models and retry.")
        info = PngImagePlugin.PngInfo()
        info.add_text("Software", f"AI detector: {mode}" + (" with inpainting" if mask else "")
                      + (" with face restoration" if count else ""))
        buf = BytesIO()
        result.save(buf, "PNG", pnginfo=info, compress_level=3)
        return Response(buf.getvalue(), media_type="image/png", headers={"X-Faces": str(count)})


app.mount("/samples", StaticFiles(directory=Path(__file__).parent / "public/samples"))
site = Path(__file__).parent / "dist"
if site.exists():
    app.mount("/", StaticFiles(directory=site, html=True))
