from io import BytesIO
import socket

import httpx
import numpy as np
import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin

import server
import analysis
from phone import PhoneAccess

client = TestClient(server.app, headers={"X-Lensora": "studio"})


def photo(fmt="PNG", tag=""):
    buf = BytesIO()
    info = PngImagePlugin.PngInfo()
    info.add_text("Software",tag)
    image = Image.new("RGB", (130,260), "#7d9cdd")
    image.save(buf,fmt,pnginfo=info)
    return buf.getvalue()


@pytest.mark.parametrize("fmt", ["JPEG","PNG","WEBP","HEIF","AVIF"])
def test_devices(fmt):
    img, _ = server.load(UploadFile(BytesIO(photo(fmt))),True)
    assert img.size == (130,260)


@pytest.mark.parametrize("tag,expected", [
    ("ChatGPT","OpenAI / DALL·E"), ("OpenAI DALL-E","OpenAI / DALL·E"),
    ("Nano Banana","Google Gemini"), ("Midjourney","Midjourney"),
    ("Stable Diffusion","Stable Diffusion"), ("Adobe Firefly","Adobe Firefly"),
    ("Leonardo.Ai","Leonardo AI"), ("Adobe Photoshop",None), ("",None)
])
def test_attribution(tag,expected):
    _, info = server.load(UploadFile(BytesIO(photo(tag=tag))),True)
    assert info["source"] == expected
    assert info["credentials"] == "None found"


def test_bad_files():
    assert client.post("/api/analyze",files={"file":b"bad data"}).status_code == 422
    assert client.post("/api/analyze",files={"file":b"ok"},headers={"X-Lensora":"wrong"}).status_code == 403
    assert client.post("/api/edit",files={"file":photo()},data={"mode":"restore","detail":120,"face":0,"lighting":30,"color":30}).status_code == 422


def test_detection_runs_offline(monkeypatch):
    connect = socket.socket.connect
    def offline(sock,address):
        if sock.family in (socket.AF_INET,socket.AF_INET6) and address[0] not in ("127.0.0.1","::1"):
            pytest.fail("Image analysis attempted an external connection")
        return connect(sock,address)
    monkeypatch.setattr(socket.socket,"connect",offline)
    with (analysis.ROOT.parent / "public/samples/alpine-lake.jpg").open("rb") as sample:
        response = client.post("/api/analyze",files={"file":sample})
    assert response.status_code == 200
    result = response.json()
    assert result["reason"] and result["kind"] == "photo"
    assert len(result["tiles"]) == 9


@pytest.mark.parametrize("mode",["restore","humanise"])
def test_png_roundtrip(mode):
    img = Image.open(BytesIO(photo())).convert("RGBA")
    img.putalpha(128)
    buf = BytesIO()
    img.save(buf,"PNG")
    response = client.post("/api/edit",files={"file":buf.getvalue()},
                           data={"mode":mode,"detail":80,"face":0,"lighting":60,"color":75})
    assert response.status_code == 200
    result = Image.open(BytesIO(response.content))
    assert result.info["Software"] == f"AI detector: {mode}"
    _, record = server.load(UploadFile(BytesIO(response.content)),True)
    assert record["action"] == f"AI detector: {mode}"
    assert result.size == img.size
    assert result.getchannel("A").getextrema() == (128,128)
    assert not np.array_equal(result,img)
    assert response.headers["Cache-Control"] == "no-store"


def test_phone_gate():
    access = PhoneAccess()
    try:
        # No LAN port is opened during testing.
        access.start(server.app,"127.0.0.1")
        local = access.url.split("/join")[0]
        with httpx.Client(trust_env=False) as guest:
            assert guest.get(local).status_code == 403
            assert guest.get(access.url).status_code == 303
            assert guest.get(local + "/").status_code == 200
            assert guest.post(local + "/api/phone/status").status_code == 403
            access.stop()
            assert access.server is None
    finally:
        access.stop()


def test_model_unavailable(monkeypatch):
    def unavailable(image):
        raise OSError("missing model")
    monkeypatch.setattr(analysis,"smaug",unavailable)
    monkeypatch.setattr(analysis,"detectra",lambda image: .01)
    data = client.post("/api/analyze",files={"file":photo(tag="Midjourney")}).json()
    assert data["source"] == "Midjourney"
    assert data["scores"]["Smaug"] is None and not data["tiles"]
    assert data["kind"] == "unknown"


@pytest.mark.parametrize("left,right,source,action,peak,expected", [
    (1,1,None,"AI generation",0,"declared"),
    (1,1,None,"AI composite",0,"edited"),
    (1,1,"Midjourney",None,0,"edited"),
    (1,1,None,None,96,"edited"),
    (97,4,None,None,0,"mixed"),
    (5,93,None,None,0,"mixed"),
    (1,1,None,None,0,"photo"),
    (49,1,None,None,0,"lean-photo"),
    (90,91,None,None,0,"synthetic"),
    (29,32,None,None,0,"lean-photo")
])
def test_evidence_decision(left,right,source,action,peak,expected):
    meta = dict(source=source,action=action)
    kind,label,reason = analysis.verdict(meta,{"Detectra":left,"Smaug":right},[peak]+[0]*8,(1024,1024))
    assert kind == expected
    assert all(s not in label + reason for s in ("Detectra","Smaug","%"))


@pytest.mark.parametrize("name",["WhatsApp Image 2026-12-14.jpeg","ai_generated.jpeg"])
def test_shared_camera_photo_does_not_require_exif(monkeypatch,name):
    # Reproduce the supplied scan, including its missing camera record.
    result = {"scores":{"Detectra":26.1,"Smaug":.04},"tiles":[.3,3,7,20,22,30,10,12,.4]}
    monkeypatch.setattr(server,"classify",lambda image: result)
    buf = BytesIO()
    Image.new("RGB",(1320,990)).save(buf,"JPEG")
    response = client.post("/api/analyze",files={"file":(name,buf.getvalue(),"image/jpeg")})
    assert response.status_code == 200
    data = response.json()
    assert not data["camera"]
    assert data["label"] == "Likely a real photo"
    assert "9 areas" in data["reason"]
    assert "camera model" not in data["reason"]
    assert data["scores"] == result["scores"]


@pytest.mark.parametrize("wider,expected",[(18,"photo"),(77,"mixed")])
def test_wider_view_can_reveal_conflicting_evidence(monkeypatch,wider,expected):
    image = Image.new("RGB",(800,600))
    def detector(view,side=440):
        if view is not image:
            return 5
        return {440:26.1,384:wider}[side]
    monkeypatch.setattr(analysis,"detectra",detector)
    monkeypatch.setattr(analysis,"smaug",lambda _: -8)
    result = analysis.classify(image)
    assert result["scores"]["Detectra"] == max(26.1,wider)
    meta = dict(source=None,action=None)
    assert analysis.verdict(meta,**result,size=image.size)[0] == expected


def test_no_model_needed_to_edit(monkeypatch):
    monkeypatch.setattr(server,"classify",lambda _: pytest.fail("Unexpected inference"))
    d = client.post("/api/analyze",files={"file":photo()},data={"scan":"false"}).json()
    assert "preview" in d and "scores" not in d


def test_legacy_edit_keeps_the_scan_result():
    _, meta = server.load(UploadFile(BytesIO(photo(tag="Lensora: humanise"))),True)
    assert meta["action"] == "AI detector: humanise"
    scores = {"Detectra":22.3, "Smaug":.04}
    kind,label,why = analysis.verdict(meta,scores,[0]*9,(1200,900))
    assert (kind,label) == ("edited","Edited image")
    assert "original" in why
    kind,_,why = analysis.verdict(meta,{"Detectra":91,"Smaug":97},[0]*8+[99],(1200,900))
    assert kind == "synthetic" and "bottom right" in why


def test_camera_explanation_requires_camera_and_low_scores():
    meta = dict(source=None,action=None,camera="Example camera")
    _,label,why = analysis.verdict(meta,{"Detectra":2,"Smaug":4},[],(320,320))
    assert label == "Likely a real photo" and "camera model" in why
    assert "areas" not in why
    _,label,why = analysis.verdict(meta,{"Detectra":92,"Smaug":4},[],(320,320))
    assert label == "Hard to tell" and "One check" in why
    meta["camera"] = ""
    _,label,why = analysis.verdict(meta,{"Detectra":2,"Smaug":4},[],(320,320))
    assert label == "Looks like a photo" and "limited" in why
