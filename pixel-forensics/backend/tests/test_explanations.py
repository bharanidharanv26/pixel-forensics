import io

import pytest
from PIL import Image, PngImagePlugin

from app.forensic import origin
from app.provenance.inspect import action_records, inspect


@pytest.fixture(autouse=True)
def disable_classifier(monkeypatch):
    monkeypatch.setenv("ENABLE_DETECTOR", "0")


def record(fields=None, exif=None):
    out = io.BytesIO()
    info = PngImagePlugin.PngInfo()
    for name, text in (fields or {}).items():
        info.add_itxt(name, text)
    Image.new("RGB", (48, 32)).save(out, format="PNG", pnginfo=info, exif=exif or b"")
    return inspect(out.getvalue())


def test_named_tool_and_prompt():
    response = origin.assess(
        None,
        record(
            {
                "Software": "Stable Diffusion",
                "parameters": "recolor the roof blue\nNegative prompt: blur",
            }
        ),
    )
    assert "Software" in response["reason"] and "Stable Diffusion" in response["reason"]
    assert "recolor the roof blue" in response["scope"]
    assert "blur" not in response["scope"] and "unverified" in response["scope"]


def test_tool_only_does_not_invent_a_region():
    response = origin.assess(None, record({"Description": "Edited with Adobe Firefly"}))
    assert "Adobe Firefly" in response["reason"]
    assert "does not say" in response["scope"]


def test_xmp_composite_is_not_classified_as_full_generation():
    data = record(
        {
            "XML:com.adobe.xmp": "<source>http://cv.iptc.org/newscodes/digitalsourcetype/compositeWithTrainedAlgorithmicMedia</source>"
        }
    )
    assert data["verification_details"]["markers"] == ["compositewithtrainedalgorithmicmedia"]
    explanation = origin.assess(None, data)
    assert "XMP" in explanation["reason"] and "mix" in explanation["scope"]


@pytest.mark.parametrize("state", ["Valid", "Invalid"])
def test_only_a_linked_ai_action_can_supply_a_change_description(state):
    actions, ai = action_records(
        {
            "assertions": [
                {
                    "label": "c2pa.actions.v2",
                    "data": {
                        "actions": [
                            {
                                "action": "c2pa.edited",
                                "digitalSourceType": "http://cv.iptc.org/newscodes/digitalsourcetype/compositeWithTrainedAlgorithmicMedia",
                                "softwareAgent": {"name": "Test Editor"},
                                "changes": [{"description": "Changed roof colour to blue"}],
                            },
                            {"action": "c2pa.edited", "description": "Cropped trees"},
                        ]
                    },
                }
            ]
        }
    )
    data = record()
    data["verification_details"].update(
        actions=actions, ai_actions=ai, declared_ai=True, validation=state
    )
    explanation = origin.assess(None, data)
    assert "Test Editor" in explanation["reason"]
    assert "Changed roof colour" in explanation["scope"]
    assert "trees" not in explanation["scope"]
    assert ("validation failed" in explanation["warning"]) == (state == "Invalid")


def test_camera_and_conflict(monkeypatch):
    exif = Image.Exif()
    exif[271] = "Canon"
    exif[272] = "Canon EOS R5"
    data = record(exif=exif)
    response = origin.assess(None, data)
    assert "Canon EOS R5" in response["reason"] and "Canon Canon" not in response["reason"]
    assert "cannot rule out" in response["scope"]
    monkeypatch.setenv("ENABLE_DETECTOR", "1")
    monkeypatch.setattr(origin, "classify", lambda rgb: {"artificial": 0.96, "human": 0.04})
    response = origin.assess(None, data)
    assert response["assessment"] == "Inconclusive"
    assert "Canon EOS R5" in response["reason"] and "0.960" in response["reason"]


def test_missing_evidence_is_inconclusive():
    response = origin.assess(None, record())
    assert response["assessment"] == "Inconclusive" and "disabled" in response["reason"]


def test_watermark_does_not_identify_objects():
    data = record()
    data["watermark_verification_status"] = "Google watermark detected"
    response = origin.assess(None, data)
    assert "Google" in response["reason"] and "does not locate" in response["scope"]
