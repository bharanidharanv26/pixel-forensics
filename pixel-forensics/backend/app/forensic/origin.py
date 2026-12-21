import os
from functools import lru_cache

from PIL import Image

MODEL = "Organika/sdxl-detector"


@lru_cache(maxsize=1)
def load():
    import torch
    from transformers import AutoImageProcessor, AutoModelForImageClassification

    path = os.getenv("DETECTOR_PATH") or MODEL
    return AutoImageProcessor.from_pretrained(
        path, use_fast=False
    ), AutoModelForImageClassification.from_pretrained(path, use_safetensors=True).eval().to(
        "cuda" if torch.cuda.is_available() else "cpu"
    )


def classify(rgb):
    import torch

    processor, model = load()
    with torch.inference_mode():
        scores = model(
            **processor(images=Image.fromarray(rgb), return_tensors="pt").to(model.device)
        ).logits.softmax(1)[0]
    return {model.config.id2label[i]: float(v) for i, v in enumerate(scores)}


def assess(rgb, record):
    result = {
        "assessment": "Inconclusive",
        "reason": "No sufficiently specific source evidence. Missing metadata is common.",
        "detector": "Disabled",
        "warning": "Metadata may be edited. Model scores are uncalibrated and may fail outside SDXL. Neither is proof of origin.",
    }
    details = record["verification_details"]
    camera = record["metadata"].get("Make") and record["metadata"].get("Model")
    if os.getenv("ENABLE_DETECTOR") == "1":
        try:
            result.update(detector=MODEL, scores=classify(rgb))
        except Exception:
            result["detector"] = "Model unavailable"
    synthetic = result.get("scores", {}).get("artificial", 0) >= 0.9
    if record["watermark_verification_status"] == "Google watermark detected":
        result.update(
            assessment="Evidence consistent with synthetic or manipulated content",
            reason="Google's verification service reported a watermark in the source.",
        )
    elif details["declared_ai"] or (synthetic and not camera):
        result.update(
            assessment="Evidence consistent with synthetic or manipulated content",
            reason="AI-related terms appear in source metadata or credentials. Review the source record."
            if details["declared_ai"]
            else "SDXL classifier exceeded the exploratory 0.90 threshold.",
        )
    elif camera and not synthetic:
        result.update(
            assessment="Evidence consistent with camera-originated content",
            reason="Camera make and model are present. This does not exclude editing.",
        )
    elif camera and synthetic:
        result["reason"] = "Camera tags and the SDXL classifier disagree."
    return result
