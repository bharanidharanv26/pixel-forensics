"""Account-free, stateless image analysis and conservative visual correction."""

import base64
import hashlib
import json
import logging
import os
import time
from collections import deque
from datetime import UTC, datetime
from threading import BoundedSemaphore, Lock

import numpy as np
from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from app.core.config import MAX_BYTES
from app.forensic import (
    diffusion_analysis,
    frequency_analysis,
    interpolation_analysis,
    noise_analysis,
    origin,
    prnu_analysis,
)
from app.forensic.common import heat, metrics, result, scale
from app.provenance.inspect import inspect
from app.restoration import deblocking, pipeline
from app.schemas.inputs import Edit, Scan
from app.services.images import decode, encode, filename, gray, resize

api = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)
# The scheduler is stateful. Serialize model calls and bound memory per process.
capacity = BoundedSemaphore(1)
lock = Lock()
recent = deque()


def admit(request: Request):
    ip = request.client.host if request.client else "local"
    now = time.monotonic()
    with lock:
        while recent and recent[0][0] < now - 60:
            recent.popleft()
        if len(recent) >= 120 or sum(address == ip for _, address in recent) >= 30:
            raise HTTPException(429, "Too many requests. Try again in a minute.")
        recent.append((now, ip))


def now():
    return datetime.now(UTC).isoformat()


def read(file):
    raw = file.file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "Each image must be at most 20 MiB.")
    return raw


def center(image):
    h, w = image.shape[:2]
    x, y = max(0, (w - 1536) // 2), max(0, (h - 1536) // 2)
    return image[y : y + 1536, x : x + 1536]


def references(files, shape):
    seen = set()
    for raw, mime in files:
        rgb = decode(raw, mime)[0]
        if rgb.shape != shape:
            continue
        g = gray(center(rgb))
        key = hashlib.sha256(g).digest()
        if key not in seen:
            seen.add(key)
            yield g


def camera(g, files, shape):
    report = prnu_analysis.analyze(g, references(files, shape))
    if report["status"] == "insufficient":
        residual = prnu_analysis.residual(g)
        report["views"] = {"Query residual": scale(residual), "Heatmap": heat(np.abs(residual))}
        report["measurements"]["values"]["Residual deviation"] = float(residual.std())
        report["methodology"]["description"] = (
            "The image residual shows high-frequency variation after removing row and column means. Comparison requires at least three usable references and sufficient variation in the uploaded image."
        )
    return report


def finding(index, report):
    v = report["measurements"]["values"]
    if report["status"] == "insufficient":
        reason = (
            "The image has too little variation."
            if v["Usable references"] >= 3
            else f"{v['Usable references']} usable references; at least 3 are required."
        )
        return f"Only the uploaded image’s residual is shown. {reason} No camera match was calculated."
    if report["status"] != "completed":
        return report["limitations"][0]
    if index == 0:
        return f"Fine detail varies by {v['Std deviation']:.2f} gray levels (standard deviation). Bright areas on the heatmap contain the strongest local changes, including edges and grain."
    if index == 1:
        return (
            f"The radial spectrum has {v['Radial peaks']} local peaks. The strongest is at {v['Strongest (cycles/px)']:.3f} cycles per pixel. Repeated structures can produce this pattern."
            if v["Radial peaks"]
            else "No prominent radial peaks were resolved. The center represents broad changes in brightness; points farther out represent finer detail."
        )
    if index == 2:
        return f"The residual correlation with {v['Usable references']} references is {v['NCC']:.4f}. Positive values indicate shared variations. Without comparison cameras this cannot identify the device."
    if index == 3:
        return f"Neighboring pixels predict the center with an average error of {v['Prediction MAE']:.2f} gray levels. The heatmap highlights stronger transitions; the chart checks whether they repeat every eight columns."
    return f"The reconstructed thumbnail differs by {v['MAE']:.2f} levels per color channel on average. Brighter regions changed more. The model works at 32 × 32, so small edits may be lost."


def event(kind, **fields):
    return json.dumps({"type": kind, **fields}, allow_nan=False, separators=(",", ":")) + "\n"


def b64(raw):
    return base64.b64encode(raw).decode("ascii")


def investigate(raw, mime, name, refs, settings):
    rgb, alpha, fmt = decode(raw, mime)
    sample = center(rgb)
    g = gray(sample)
    yield event(
        "source",
        name=name,
        width=rgb.shape[1],
        height=rgb.shape[0],
        format=fmt,
        sample=[g.shape[1], g.shape[0]],
    )
    yield event("progress", task="Checking for AI generation and editing")
    prov = inspect(raw, settings.verify_google)
    summary = origin.assess(rgb, prov)
    defects = deblocking.inspect(sample)
    summary.update(defects=defects, provenance=prov, processed_at=now())
    if settings.auto_restore:
        yield event("assessment", summary=summary)
        try:
            yield from render(rgb, alpha, pipeline.automatic(defects["measurements"]), None, prov)
        except Exception:
            logger.exception("Automatic correction failed")
            yield event("cleanup_error", message="Automatic correction failed. Try the manual editor.")
    methods = [
        ("Noise residual", lambda: noise_analysis.analyze(g, settings.sigma, settings.kernel)),
        ("Frequency spectrum", lambda: frequency_analysis.analyze(g)),
        ("Camera fingerprint", lambda: camera(g, refs, rgb.shape)),
        ("Interpolation", lambda: interpolation_analysis.analyze(g)),
        ("Diffusion reconstruction", lambda: diffusion_analysis.analyze(rgb, True)),
    ]
    for i, (label, fn) in enumerate(methods):
        yield event("progress", task=label)
        started = time.monotonic()
        try:
            module = fn()
        except HTTPException:
            module = result(
                label,
                "A reference could not be decoded. Choose valid camera images and try again.",
                status="failed",
            )
        except Exception:
            logger.exception("Could not compute %s", label)
            module = result(
                label, "This method could not run. Check the server model installation.", status="failed"
            )
        module.update(
            module_name=label,
            processing_time_ms=round(1000 * (time.monotonic() - started)),
            finding=finding(i, module),
        )
        module["views"] = {k: b64(encode(resize(v, 1200))) for k, v in module["views"].items()}
        yield event("module", module=module)
    yield event("complete", summary=summary)


def restore(raw, mime, settings, mask):
    rgb, alpha, _ = decode(raw, mime)
    selection = None
    if mask:
        selection = decode(mask, "image/png", mask=True)[0]
        if selection.shape != rgb.shape:
            raise HTTPException(422, "Mask dimensions must match the image.")
        if not np.any(selection[:, :, [0, 2]]):
            raise HTTPException(
                422, "The mask is empty. Select an area or clear the mask to edit the full image."
            )
    yield from render(rgb, alpha, settings, selection, inspect(raw))


def render(rgb, alpha, settings, selection, prov):
    yield event(
        "progress",
        task="Applying gentle corrections" if selection is None else "Refining the selected pixels",
    )
    out = pipeline.apply(rgb, settings, selection)
    yield event("progress", task="Comparing with the original")
    source_hash = prov["metadata"]["SHA-256"]
    note = f"Pixel Forensics restored derivative. Original SHA-256: {source_hash}. Credentials apply to the original only."
    details = prov["verification_details"]
    markers = details["markers"]
    if markers:
        note += " Original metadata terms: " + ", ".join(markers) + "."
    note += " Original C2PA: " + prov["c2pa_status"] + "."
    if details.get("issuer"):
        note += (
            " Source issuer: "
            + details["issuer"]
            + ". Recorded actions: "
            + json.dumps(details["actions"])
            + "."
        )
    note += " Adjustments: " + json.dumps(settings.model_dump(), separators=(",", ":"))
    data = encode(out, alpha, note=note)
    delta = np.abs(rgb.astype(np.int16) - out).mean(2, dtype=np.float32)
    # Fixed scale keeps no change black and makes small edits visible.
    diff = np.clip(delta * 12, 0, 255).astype("uint8")
    report = dict(
        source_sha256=source_hash,
        output_sha256=hashlib.sha256(data).hexdigest(),
        settings=settings.model_dump(),
        processed_at=now(),
        mask_sha256=hashlib.sha256(selection).hexdigest() if selection is not None else None,
        changed_pixels=int(np.count_nonzero(delta)),
        dimensions=[rgb.shape[1], rgb.shape[0]],
        metrics=metrics(resize(rgb, 1024), resize(out, 1024)),
    )
    yield event("restored", image=b64(data), difference=b64(encode(resize(diff, 1600))), manifest=report)


def stream(fn, *args):
    # Handle disconnects safely: the generator owns the slot only while computing.
    def run():
        if not capacity.acquire(timeout=20):
            yield event("error", message="The image processor is busy. Please try again shortly.")
            return
        try:
            yield from fn(*args)
        except HTTPException as exc:
            yield event("error", message=exc.detail)
        except Exception:
            logger.exception("Image processing failed")
            yield event("error", message="Processing failed. Try a smaller image or a different format.")
        finally:
            capacity.release()

    return StreamingResponse(
        run(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
    )


@api.get("/capabilities")
def capabilities():
    return {k: os.getenv("ENABLE_" + k) == "1" for k in ("GOOGLE", "DIFFUSION", "DETECTOR")}


@api.post("/investigate")
def analyze(
    request: Request,
    file: UploadFile,
    references: list[UploadFile] | None = None,
    settings: str = Form("{}"),
):
    admit(request)
    if len(references or []) > 16:
        raise HTTPException(422, "Select up to 16 camera references.")
    try:
        options = Scan.model_validate_json(settings)
    except ValidationError:
        raise HTTPException(422, "Invalid analysis settings.") from None
    return stream(
        investigate,
        read(file),
        file.content_type,
        filename(file.filename),
        [(read(f), f.content_type) for f in references or []],
        options,
    )


@api.post("/restore")
def edit(request: Request, file: UploadFile, mask: UploadFile | None = None, settings: str = Form("{}")):
    admit(request)
    try:
        options = Edit.model_validate_json(settings)
    except ValidationError:
        raise HTTPException(422, "Invalid adjustment values.") from None
    if options.inpaint or options.filter == "Neural":
        raise HTTPException(422, "Choose a supported non-generative correction.")
    return stream(restore, read(file), file.content_type, options, read(mask) if mask else None)
