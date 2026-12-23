from io import BytesIO
import socket
from pathlib import Path

import httpx
import numpy as np
import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin

import server
import analysis
import forensics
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
    with (Path(__file__).parents[1] / "public/samples/alpine-lake.jpg").open("rb") as sample:
        response = client.post("/api/analyze",files={"file":sample})
    assert response.status_code == 200
    result = response.json()
    assert result["reason"] and result["kind"] == "photo"
    assert set(result["factors"]) == set(forensics.GROUPS)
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


@pytest.mark.parametrize("field",["mask","portrait_mask"])
def test_brush_changes_only_selection(field):
    pixels = np.random.default_rng(23).integers(70,100,(240,300,3),dtype="uint8")
    pixels[90:120,80:110] = 240
    alpha = np.zeros((240,300),dtype="uint8")
    alpha[80:130,70:120] = 255
    def png(data):
        buf = BytesIO()
        Image.fromarray(data).save(buf,"PNG")
        return buf.getvalue()
    response = client.post("/api/edit",files={"file":png(pixels),field:png(alpha)},data={
        "mode":"restore","detail":0,"lighting":0,"color":0,"face":90 if field=="portrait_mask" else 0})
    assert response.status_code == 200
    edited = np.asarray(Image.open(BytesIO(response.content)))
    assert np.array_equal(pixels[alpha==0],edited[alpha==0])
    assert not np.array_equal(pixels[alpha>0],edited[alpha>0])
    if field=="mask":
        assert edited[100,95].max() < 150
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
    monkeypatch.setattr(analysis,"scan",unavailable)
    with (Path(__file__).parents[1] / "public/samples/portrait.jpg").open("rb") as sample:
        data = client.post("/api/analyze",files={"file":sample}).json()
    assert data["scores"]["Overall"] is None and not data["tiles"]
    assert data["kind"] == "unknown"


@pytest.mark.parametrize("score,source,action,peak,expected", [
    (1,None,"AI generation",0,"declared"),
    (1,None,"AI composite",0,"edited"),
    (1,"Midjourney",None,0,"edited"),
    (1,None,None,96,"mixed"),
    (25,None,None,0,"photo"),
    (25.1,None,None,0,"unknown"),
    (75,None,None,0,"synthetic"),
    (74.9,None,None,0,"unknown")
])
def test_evidence_decision(score,source,action,peak,expected):
    meta = dict(source=source,action=action)
    kind,label,reason = analysis.verdict(meta,{"Overall":score},[peak]+[0]*8,(1024,1024))
    assert kind == expected
    assert all(s not in label + reason for s in ("Detectra","Smaug","%"))


@pytest.mark.parametrize("name",["WhatsApp Image 2026-12-14.jpeg","ai_generated.jpeg"])
def test_shared_camera_photo_does_not_require_exif(monkeypatch,name):
    result = {"scores":{"Overall":12},"tiles":[.3,3,7,20,22,30,10,12,.4],"factors":{"Edges":-1.2}}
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


def test_flat_and_tiny_images_do_not_get_camera_verdicts():
    meta = dict(source=None,action=None,camera="Example")
    for size in [(800,600),(191,192),(200,1000)]:
        result = analysis.classify(Image.new("RGB",size))
        assert analysis.verdict(meta,**result,size=size)[0] == "unknown"


def test_model_paths_explain_the_score():
    model = forensics.weights()
    rows = np.stack([forensics.features(np.zeros((128,128,3),"uint8")),
                     forensics.features(np.full((128,128,3),255,"uint8"))])
    for key in ("local","whole"):
        logits,effects = forensics.predict(model,key,rows)
        bias = model[key+"_nodes"][model[key+"_roots"],4].sum()
        np.testing.assert_allclose(logits,bias+effects.sum(1),atol=1e-6)


def test_explanation_uses_features_in_the_direction_of_the_verdict():
    factors = {"Edges":-.8,"Color":1.1,"Grain":.2}
    meta = dict(source=None,action=None)
    _,_,why = analysis.verdict(meta,{"Overall":90},[],(800,600),factors)
    assert "color patterns" in why and "edges" not in why
    _,_,why = analysis.verdict(meta,{"Overall":10},[],(800,600),factors)
    assert "edges" in why and "color patterns" not in why


def test_no_model_needed_to_edit(monkeypatch):
    monkeypatch.setattr(server,"classify",lambda _: pytest.fail("Unexpected inference"))
    d = client.post("/api/analyze",files={"file":photo()},data={"scan":"false"}).json()
    assert "preview" in d and "scores" not in d


def test_legacy_edit_keeps_the_scan_result():
    _, meta = server.load(UploadFile(BytesIO(photo(tag="Lensora: humanise"))),True)
    assert meta["action"] == "AI detector: humanise"
    scores = {"Overall":22.3}
    kind,label,why = analysis.verdict(meta,scores,[0]*9,(1200,900))
    assert (kind,label) == ("edited","Edited image")
    assert "original" in why
    kind,_,why = analysis.verdict(meta,{"Overall":91},[0]*8+[99],(1200,900))
    assert kind == "synthetic" and "bottom right" in why


def test_camera_explanation_requires_camera_and_low_scores():
    meta = dict(source=None,action=None,camera="Example camera")
    _,label,why = analysis.verdict(meta,{"Overall":2},[],(320,320))
    assert label == "Likely a real photo" and "camera model" in why
    assert "areas" not in why
    _,label,why = analysis.verdict(meta,{"Overall":80,"Fine detail":92,"Whole image":4},[],(320,320))
    assert label == "Hard to tell" and "different answers" in why
    meta["camera"] = ""
    _,label,why = analysis.verdict(meta,{"Overall":2},[],(320,320))
    assert label == "Likely a real photo" and "camera model" not in why


def test_shooting_settings_help_only_when_photo_evidence_agrees():
    buf = BytesIO()
    exif = Image.Exif()
    exif[272] = "Example camera"
    exif[34665] = {34855:200,33437:2.8,37386:35}
    Image.new("RGB",(640,480)).save(buf,"JPEG",exif=exif)
    _,meta = server.load(UploadFile(BytesIO(buf.getvalue())),True)
    assert meta["capture"] == {"ISO":"200","Aperture":"f/2.8","Focal length":"35 mm"}
    assert analysis.verdict(meta,{"Overall":40},[],(640,480))[0] == "photo"
    assert analysis.verdict(meta,{"Overall":91},[],(640,480))[0] == "mixed"
    meta["action"] = "AI generation"
    assert analysis.verdict(meta,{"Overall":8},[],(640,480))[0] == "declared"
