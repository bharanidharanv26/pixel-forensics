import base64
import hashlib
import io
import json
from unittest.mock import Mock

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.forensic import origin
from app.main import app
from app.provenance import watermark
from app.services.images import decode, encode

client = TestClient(app)
rgb = np.random.default_rng(10).integers(70, 200, (90, 120, 3), dtype=np.uint8)
raw = encode(rgb, note="Stable Diffusion")
source = ("file", ("photo.png", raw, "image/png"))


def submit(route, files, settings=None):
    res = client.post("/api/" + route, files=files, data={"settings": json.dumps(settings or {})})
    assert res.status_code == 200, res.text[:200]
    return [json.loads(line) for line in res.iter_lines()]


@pytest.mark.parametrize("count", [0, 2, 3])
def test_public_scan(count, monkeypatch):
    monkeypatch.setenv("ENABLE_DIFFUSION", "0")
    monkeypatch.setenv("ENABLE_DETECTOR", "0")
    refs = [("references", ("ref.png", encode(rgb + i + 1), "image/png")) for i in range(count)]
    if refs:
        refs.append(refs[-1])
    events = submit("investigate", [source, *refs])
    methods = [e["module"] for e in events if e["type"] == "module"]
    assert len(methods) == 5
    assert all(m["finding"] and m["views"] for m in methods[:4])
    assert methods[2]["measurements"]["values"]["Usable references"] == count
    assert methods[2]["status"] == ("completed" if count >= 3 else "insufficient")
    assert methods[-1]["status"] == "skipped"
    assert "AI generation or editing" in events[-1]["summary"]["assessment"]


@pytest.mark.parametrize(
    "score,expected", [(0.1, "No clear signs"), (0.7, "Inconclusive"), (0.96, "Possibly AI")]
)
def test_quick_result(monkeypatch, score, expected):
    monkeypatch.setenv("ENABLE_DIFFUSION", "0")
    monkeypatch.setenv("ENABLE_DETECTOR", "1")
    monkeypatch.setattr(origin, "classify", lambda rgb: {"artificial": score, "human": 1 - score})
    data = encode(rgb)
    events = submit("investigate", [("file", ("photo.png", data, "image/png"))], {"auto_restore": True})
    kinds = [e["type"] for e in events]
    assert kinds.index("assessment") < kinds.index("restored") < kinds.index("module")
    assert events[kinds.index("assessment")]["summary"]["assessment"].startswith(expected)
    result = events[kinds.index("restored")]
    assert result["manifest"]["source_sha256"] == hashlib.sha256(data).hexdigest()
    assert result["manifest"]["settings"]["color"] == 100
    assert result["manifest"]["settings"]["noise"] == 32
    assert decode(base64.b64decode(result["image"]))[0].shape == rgb.shape
    assert kinds.count("module") == 5 and kinds[-1] == "complete"


def test_cleanup_failure_preserves_assessment(monkeypatch):
    from app.restoration import pipeline

    monkeypatch.setenv("ENABLE_DIFFUSION", "0")
    monkeypatch.setenv("ENABLE_DETECTOR", "0")
    monkeypatch.setattr(pipeline, "apply", Mock(side_effect=ValueError()))
    events = submit("investigate", [source], {"auto_restore": True})
    assert "cleanup_error" in [e["type"] for e in events]
    assert events[-1]["type"] == "complete"


def test_region_and_provenance():
    mask = np.zeros_like(rgb)
    mask[20:35, :, 2] = 255
    mask[:, 60:, 0] = 255
    out = submit("restore", [source, ("mask", ("m.png", encode(mask), "image/png"))], {"brightness": 7})[
        -1
    ]
    data = base64.b64decode(out["image"])
    edited = decode(data)[0]
    changed = np.any(edited != rgb, axis=2)
    assert (
        changed.any() and not changed[:20].any() and not changed[35:].any() and not changed[:, 60:].any()
    )
    assert out["manifest"]["source_sha256"] == hashlib.sha256(raw).hexdigest()
    assert out["manifest"]["output_sha256"] == hashlib.sha256(data).hexdigest()
    note = Image.open(io.BytesIO(data)).info["Description"]
    assert "stable diffusion" in note and out["manifest"]["source_sha256"] in note


def test_rejected_uploads():
    assert submit("investigate", [("file", ("bad.png", b"bad", "image/png"))])[-1]["type"] == "error"
    assert (
        submit("restore", [source, ("mask", ("m.png", encode(rgb[:30]), "image/png"))])[-1]["type"]
        == "error"
    )
    assert (
        client.post("/api/restore", files=[source], data={"settings": '{"inpaint":true}'}).status_code
        == 422
    )


def test_google_requires_consent(monkeypatch):
    check = Mock(return_value="ACCEPT")
    monkeypatch.setenv("ENABLE_GOOGLE", "1")
    monkeypatch.setattr(watermark, "predict", check)
    assert watermark.verify(raw, False) == "Not requested"
    check.assert_not_called()
    assert watermark.verify(raw, True) == "Google watermark detected"
    check.side_effect = RuntimeError()
    assert watermark.verify(raw, True) == "Verification inconclusive"
