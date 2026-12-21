"""Single-file CPU workflow for use without any cloud account or server."""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import numpy as np

from app.api.public import center as crop
from app.api.public import now
from app.core.config import MAX_BYTES
from app.forensic import (
    diffusion_analysis,
    frequency_analysis,
    interpolation_analysis,
    noise_analysis,
    origin,
    prnu_analysis,
)
from app.forensic.common import heat, metrics
from app.provenance.inspect import inspect
from app.restoration import deblocking, pipeline
from app.schemas.inputs import Edit
from app.services.images import decode, encode, gray, resize
from app.services.reports import export


def load(path):
    with path.open("rb") as file:
        return file.read(MAX_BYTES + 1)


def run(source: Path, folder: Path, settings: Edit, refs=(), diffusion=False, mask=None):
    raw = load(source)
    rgb, alpha, fmt = decode(raw)
    prov = inspect(raw)
    h, w = rgb.shape[:2]
    folder.mkdir(parents=True, exist_ok=False)
    job = {"id": str(uuid4()), "created_at": now()}
    data = {
        "job": job,
        "original": {
            "original_filename": source.name,
            "image_width": w,
            "image_height": h,
            "image_format": fmt,
            "storage_path": "source",
        },
        "modules": [],
        "provenance": prov,
    }
    sample = crop(rgb)
    g = gray(sample)

    def references():
        seen = set()
        for path in refs:
            a = decode(load(path))[0]
            if a.shape == rgb.shape:
                ref = gray(crop(a))
                key = hashlib.sha256(ref).digest()
                if key not in seen:
                    seen.add(key)
                    yield ref

    for i, (name, fn) in enumerate(
        [
            ("Noise residual", lambda: noise_analysis.analyze(g)),
            ("Frequency domain", lambda: frequency_analysis.analyze(g)),
            ("Camera fingerprint", lambda: prnu_analysis.analyze(g, references())),
            ("Interpolation", lambda: interpolation_analysis.analyze(g)),
            ("Diffusion reconstruction", lambda: diffusion_analysis.analyze(rgb, diffusion)),
        ]
    ):
        start = perf_counter()
        report = fn()
        report.update(
            module_name=name,
            processing_time_ms=round(1000 * (perf_counter() - start)),
            visualization_paths={},
        )
        for label, view in report.pop("views").items():
            path = f"{i + 1}-{label}.png"
            (folder / path).write_bytes(encode(view))
            report["visualization_paths"][label] = path
        data["modules"].append(report)
    summary = origin.assess(rgb, prov)
    summary.update(
        sample=f"Native center {g.shape[1]} x {g.shape[0]} for modules 1-4.",
        defects=deblocking.inspect(sample),
    )
    selection = decode(load(mask), "image/png", mask=True)[0] if mask else None
    restored = pipeline.apply(rgb, settings, selection)
    note = f"Pixel Forensics derivative of {prov['metadata']['SHA-256']}; job {job['id']}. Source terms: {', '.join(prov['verification_details']['markers'])}. See report.json for provenance and edits."
    image = encode(restored, alpha, note=note)
    (folder / "restored.png").write_bytes(image)
    diff = heat(np.abs(rgb.astype(np.int16) - restored).mean(2))
    (folder / "difference.png").write_bytes(encode(resize(diff, 1600)))
    summary.update(
        settings=settings.model_dump(),
        output_sha256=hashlib.sha256(image).hexdigest(),
        mask_sha256=hashlib.sha256(selection).hexdigest() if mask else None,
        change_at_1024px=metrics(resize(rgb, 1024), resize(restored, 1024)),
    )
    job.update(
        completed_at=now(),
        summary=summary,
        preview=False,
        output={"path": "restored.png", "difference": "difference.png"},
    )

    def read(bucket, path):
        return raw if path == "source" else (folder / path).read_bytes()

    for ext in ("json", "pdf"):
        (folder / f"report.{ext}").write_bytes(export(data, ext, read=read).body)
    print(summary["assessment"], folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("new_folder", type=Path)
    parser.add_argument("--reference", type=Path, action="append", default=[])
    parser.add_argument("--mask", type=Path)
    parser.add_argument("--settings", type=json.loads, default={})
    parser.add_argument("--diffusion", action="store_true")
    args = parser.parse_args()
    run(args.image, args.new_folder, Edit(**args.settings), args.reference, args.diffusion, args.mask)
