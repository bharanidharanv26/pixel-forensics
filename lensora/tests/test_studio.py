from io import BytesIO

import httpx
import numpy as np
import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin

import server
import analysis
import truthscan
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


def test_truthscan_requires_local_consent_and_key(monkeypatch):
    local = TestClient(server.app,base_url="http://localhost",client=("127.0.0.1",5000),
                       headers={"X-Lensora":"studio"})
    data = photo("JPEG")
    sent = []
    monkeypatch.setattr(truthscan,"scan",lambda *args: sent.append(args) or {"label":"Test"})
    monkeypatch.delenv("TRUTHSCAN_API_KEY",raising=False)
    def ask(studio,confirm=True):
        return studio.post("/api/truthscan",files={"file":("private.png",data)},data={"consent":confirm})
    assert ask(local).status_code == 403
    monkeypatch.setenv("TRUTHSCAN_API_KEY","test-only")
    assert ask(local,False).status_code == 403
    assert ask(client).status_code == 403
    assert not sent
    assert ask(local).json() == {"label":"Test"}
    assert sent == [(data,"jpg","image/jpeg","test-only")]


def test_truthscan_uses_final_verdict_and_separates_credentials():
    def respond(req):
        if req.url.path == "/get-presigned-url":
            assert req.headers["apikey"] == "test-only"
            assert req.url.params["file_name"] == "image.jpg"
            return httpx.Response(200,json={"presigned_url":"https://nyc3.digitaloceanspaces.com/test",
                                            "file_path":"uploads/test"})
        assert "apikey" not in req.headers
        if req.method == "PUT":
            assert req.content == b"sample" and req.headers["x-amz-acl"] == "private"
            return httpx.Response(200)
        if req.url.path == "/detect":
            assert b"test-only" in req.content
            return httpx.Response(200,json={"id":"test-job","status":"pending"})
        assert req.url.path == "/query" and b"test-only" not in req.content
        return httpx.Response(200,json={"status":"done","result":3,"result_details":{
            "final_result":"AI Edited","analysis_results":{"detailedReasoning":"Example explanation."}}})
    with httpx.Client(transport=httpx.MockTransport(respond)) as api:
        assert truthscan.compare(api,b"sample","jpg","image/jpeg","test-only") == {
            "label":"Likely edited with AI","reason":"Example explanation."}
    assert truthscan.interpretation({"confidence":95})["label"] == "Hard to tell"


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
