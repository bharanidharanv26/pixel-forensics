import os
import re
from functools import lru_cache

from PIL import Image

from app.provenance.inspect import AI_TERMS, SOURCE_TYPES, short_text

MODEL = "Organika/sdxl-detector"
FLAG_THRESHOLD = 0.90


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


def declared_content(record):
    """Explain exactly what the file declares, without attributing arbitrary pixels."""
    details = record["verification_details"]
    actions = details.get("ai_actions", [])
    if actions:
        action = next((a for a in reversed(actions) if a["description"]), actions[-1])
        software = f" in {action['software']}" if action["software"] else ""
        operation = {
            "c2pa.created": "creation",
            "c2pa.edited": "editing",
            "c2pa.placed": "placement",
        }.get(action["action"], "processing")
        reason = f"The file’s content credentials (C2PA) report AI use during {operation}{software}."
        if action["description"]:
            scope = f"The recorded action says “{action['description']}”."
        elif SOURCE_TYPES[action["source_type"]] == "composite":
            scope = "The record describes a composite containing generated material. It does not name the affected objects."
        elif action["action"] == "c2pa.created":
            scope = "The creation record describes the image as AI-generated. It does not identify individual objects."
        else:
            scope = "The record indicates AI use in this step without identifying a specific region."
        warning = {
            "Trusted": "The credential is trusted. It records the issuer’s claim about this file.",
            "Valid": "The credential is valid, but the issuer’s trust has not been confirmed.",
            "Invalid": "Credential validation failed. Treat this declaration as unverified.",
        }.get(details.get("validation"), "The credential could not be verified.")
        return reason, scope, warning

    matches = details.get("marker_fields", {})
    terms = details.get("markers", [])
    term = next((t for t in terms if t in SOURCE_TYPES and "XMP" in matches.get(t, [])), None)
    if term:
        reason = f"The XMP metadata contains the source label “{AI_TERMS[term]}”."
        scope = (
            "This label describes a mix of generated and existing content. It does not identify the edited area."
            if SOURCE_TYPES[term] == "composite"
            else "This label refers to AI-generated content. It gives no object or region details."
        )
    else:
        term = next((t for t in terms if "Software" in matches.get(t, [])), terms[0])
        field = matches.get(term, ["metadata"])[0]
        name = AI_TERMS.get(term, term)
        reason = f"The file’s {field} field mentions “{name}”."
        if term == "negative prompt:":
            reason += " This is a common setting in image generators."
        scope = "The file does not say whether AI created the whole image or edited a specific part."
        meta = record["metadata"]
        prompt = (
            meta.get("prompt")
            or re.split("negative prompt:", meta.get("parameters", ""), maxsplit=1, flags=re.I)[0]
        )
        prompt = short_text(prompt)
        if prompt and not prompt.startswith(("{", "[")):
            scope = f"The saved prompt says “{prompt}”. This describes a request; actual edits are unverified."
    return reason, scope, "Metadata can be changed. A tool name or label alone cannot prove AI use."


def assess(rgb, record):
    result = {
        "assessment": "Inconclusive",
        "detector": "Disabled",
        "scope_title": "What remains unknown",
        "scope": "The available evidence cannot establish how the image was created or edited.",
        "warning": "AI detectors can miss edits and flag real photos.",
    }
    details = record["verification_details"]
    meta = record["metadata"]
    make, model = short_text(meta.get("Make")), short_text(meta.get("Model"))
    camera = ""
    if make and model:
        camera = model if model.lower().startswith(make.lower()) else f"{make} {model}"
    if os.getenv("ENABLE_DETECTOR") == "1":
        try:
            result.update(detector=MODEL, scores=classify(rgb))
        except Exception:
            result["detector"] = "Model unavailable"
    score = result.get("scores", {}).get("artificial")
    flagged = score is not None and score >= FLAG_THRESHOLD
    watermark = record["watermark_verification_status"] == "Google watermark detected"
    if watermark or details["declared_ai"]:
        reason = "Google’s verification service detected its AI watermark in this upload."
        scope = "The watermark applies to the image. It does not locate generated objects or edits."
        warning = "A watermark alone cannot distinguish full generation from a partial edit."
        if details["declared_ai"]:
            declaration, scope, warning = declared_content(record)
            reason = f"{reason} {declaration}" if watermark else declaration
        result.update(
            assessment="AI watermark detected" if watermark else "Signs of AI generation or editing",
            reason=reason,
            scope_title="What was generated?",
            scope=scope,
            warning=warning,
        )
    elif camera and score is not None and score >= 0.5:
        result.update(
            reason=f"The file lists a {camera} camera, but the AI score is {score:.3f} on a 0–1 scale.",
            scope="A camera photo can contain later AI edits. The available evidence cannot identify a changed area.",
        )
    elif flagged:
        result.update(
            assessment="Possibly AI-generated",
            reason=f"The detector’s AI score of {score:.3f} reached the {FLAG_THRESHOLD:.2f} flagging threshold. No AI declaration was found in the checked metadata.",
            scope_title="What was generated?",
            scope="The detector scores the image as a whole. It cannot tell which object or area was generated.",
            warning="The score is not a probability. Real photos can also be flagged.",
        )
    elif camera:
        exposure = short_text(meta.get("ExposureTime"))
        extra = f" with a recorded exposure of {exposure} seconds" if exposure else ""
        result.update(
            assessment="Camera origin suggested",
            reason=f"The camera metadata lists {camera}{extra}. No AI declaration was found in the checked fields.",
            scope_title="What this means",
            scope="These details are consistent with a camera capture. They cannot rule out later AI editing.",
            warning="Camera information can be copied or changed.",
        )
    elif score is not None and score < 0.5:
        human = result["scores"]["human"]
        result.update(
            assessment="No clear signs of AI generation",
            reason=f"The detector scored non-AI higher ({human:.3f}) than AI ({score:.3f}). The checked metadata contains no AI declaration.",
            scope_title="What this means",
            scope="The source is unverified. A small AI edit could go undetected, even in a real photograph.",
            warning="These are model scores, not probabilities of authenticity.",
        )
    elif score is not None:
        result.update(
            reason=f"The AI score was {score:.3f}, below the {FLAG_THRESHOLD:.2f} flagging threshold. The file provided no independent confirmation.",
            scope="The detector cannot reliably distinguish a generated image from an edited or original photo here.",
            warning="The score is not a probability of AI use.",
        )
    else:
        status = "disabled" if result["detector"] == "Disabled" else "unavailable"
        result["reason"] = (
            f"The classifier was {status}. The checked fields contain neither an AI declaration nor a complete camera make and model."
        )
        result["warning"] = "Missing metadata is common after sharing or re-exporting an image."
    return result
