import io
import os

import numpy as np
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from app.forensic import (
    diffusion_analysis,
    frequency_analysis,
    interpolation_analysis,
    noise_analysis,
    prnu_analysis,
)
from app.main import app
from app.provenance.inspect import inspect
from app.restoration import deblocking, pipeline
from app.schemas.inputs import Edit
from app.services.images import decode, encode, filename, gray

rgb = np.random.default_rng(9).integers(80, 160, (97, 128, 3), dtype=np.uint8)
g = gray(rgb)


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
@pytest.mark.parametrize("mode", ["RGB", "L"])
def test_decode(fmt, mode):
    f = io.BytesIO()
    Image.fromarray(rgb).convert(mode).save(f, fmt)
    data = f.getvalue()
    assert decode(data)[0].shape == rgb.shape
    assert inspect(data)["metadata"]["Format"] == fmt
    with pytest.raises(HTTPException):
        decode(data[: len(data) // 2])


def test_validation():
    assert filename("../../abc!?.png") == "abc__.png"
    for data in [b"bad", b"x" * 22_000_000, encode(np.zeros((16, 10001, 3), np.uint8))]:
        with pytest.raises(HTTPException):
            decode(data)
    with pytest.raises(HTTPException):
        decode(encode(rgb), "image/jpeg")


def test_analyses():
    assert noise_analysis.analyze(g)["measurements"]["values"]["Variance"] > 0
    assert noise_analysis.analyze(np.ones_like(g))["measurements"]["values"]["Variance"] == 0
    assert len(frequency_analysis.analyze(g)["measurements"]["series"]) == 101
    assert interpolation_analysis.analyze(g)["views"]["Correlation"].shape[0] == 97
    assert prnu_analysis.analyze(g, [])["status"] == "insufficient"
    refs = [g + np.random.default_rng(i).normal(0, 5, g.shape).astype("float32") for i in range(4)]
    assert prnu_analysis.analyze(g, refs)["measurements"]["values"]["NCC"] > 0.8
    assert diffusion_analysis.analyze(rgb, False)["status"] == "skipped"


@pytest.mark.parametrize("method", ["Bilateral", "Non-local means", "Wavelet", "Gaussian", "Median"])
def test_mask(method):
    m = np.zeros_like(rgb)
    m[:70, :, 2] = 255
    m[:20, :, 0] = 255
    a = pipeline.apply(
        rgb, Edit(filter=method, noise=65, brightness=5, contrast=3, local=5, texture=30, edge=12), m
    )
    assert np.array_equal(a[:20], rgb[:20]) and np.array_equal(a[70:], rgb[70:])
    assert not np.array_equal(a[20:70], rgb[20:70])
    assert np.array_equal(decode(encode(a))[0], a)


def test_restore():
    assert pipeline.apply(rgb, Edit(noise=90, detail=0, color=0, filter="Gaussian")).std() < rgb.std()
    a = np.full_like(rgb, 120)
    a[:, :8] = 126
    assert deblocking.apply(a, 100)[:, 7].mean() < 126
    assert "findings" in deblocking.inspect(rgb)
    m = np.zeros_like(rgb)
    m[5:10, 5:10, 2] = 255
    assert pipeline.apply(rgb, Edit(inpaint=True), m).shape == rgb.shape
    assert inspect(encode(rgb, note="Stable Diffusion"))["verification_details"]["declared_ai"]


@pytest.mark.skipif(os.getenv("ENABLE_DIFFUSION") != "1", reason="optional models")
def test_models():
    from app.forensic.origin import classify

    out = diffusion_analysis.analyze(rgb, True)
    assert out["measurements"]["values"]["MSE"] > 0
    assert out["views"]["Reconstruction"].shape == (32, 32, 3)
    assert 0 <= classify(rgb)["artificial"] <= 1
    assert pipeline.apply(rgb, Edit(filter="Neural")).shape == rgb.shape


def test_public_access():
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/api/capabilities").status_code == 200
    assert client.get("/api/images").status_code == 404
    assert client.get("/login").status_code == 404
