from functools import lru_cache
from io import BytesIO
import json
import logging
import math
import re

import c2pa
import numpy as np
import onnxruntime as ort
from PIL import Image

from download import ROOT

SOURCES = {
    "OpenAI / DALL·E": r"openai|chatgpt|dall[·. -]?e\b|gpt[- ]image",
    "Google Gemini": r"gemini|nano[-_ ]?banana",
    "Google Imagen": r"google imagen|\bimagen[- ]?\d",
    "Midjourney": r"midjourney",
    "Stable Diffusion": r"stable[- ]?diffusion|\bsdxl\b|stability ai",
    "Adobe Firefly": r"firefly",
    "Leonardo AI": r"leonardo[. ]?ai",
    "FLUX": r"\bflux[.12_-]|black forest labs",
    "ComfyUI": r"comfyui|ksampler",
    "Grok": r"grok[- ](?:image|imagine|2-image)",
    "Ideogram": r"ideogram\.ai|ideogram[- ]\d",
    "InvokeAI": r"invokeai",
    "Fooocus": r"fooocus",
}


def credentials(data, mime):
    if b"c2pa" not in data:
        return "None found", ""
    try:
        settings = {"verify": {"remote_manifest_fetch": False, "ocsp_fetch": False}}
        with c2pa.Settings.from_dict(settings) as opts, c2pa.Context(opts) as ctx:
            with c2pa.Reader(mime, BytesIO(data), context=ctx) as reader:
                manifest = reader.get_active_manifest() or {}
                state = reader.get_validation_state() or "Unknown"
                fields = [manifest.get(key) for key in ("claim_generator", "claim_generator_info", "signature_info")]
                for assertion in manifest.get("assertions", []):
                    if assertion.get("label", "").startswith("c2pa.actions"):
                        fields.append(assertion.get("data"))
                return state, json.dumps(fields,ensure_ascii=False)[:100000]
    except Exception:
        return "Could not verify", ""


def evidence(data, image):
    state, claims = credentials(data, image.get_format_mimetype())
    exif = image.getexif()
    camera = str(exif.get(272, ""))[:64]
    software = str(exif.get(305) or image.info.get("Software", ""))[:90]
    texts = [str(exif.get(270, "")), str(exif.get_ifd(34665).get(37510, ""))]
    for key in ("xmp", "XML:com.adobe.xmp", "parameters", "workflow", "prompt", "Description",
                "comment", "Comment", "CreatorTool", "Author", "generation_data", "invokeai_metadata"):
        value = image.info.get(key)
        if isinstance(value, bytes):
            value = value[:65536].replace(b"\x00",b"").decode("utf-8", "replace")
        if isinstance(value, str):
            texts.append(value[:65536])
    text = "\n".join(texts)
    source, origin = None, None
    for record, via in ((claims, "C2PA claim"), (software, "Software tag"), (text, "File metadata")):
        for name, pattern in SOURCES.items():
            if re.search(pattern, record, re.I):
                source, origin = name, via
                break
        if source:
            break
    if not source and re.search(r"Steps: \d+, Sampler: .+CFG scale:", text):
        source, origin = "Diffusion workflow", "File metadata"
    # A free-text prompt may mention an AI tool without that tool having made the file.
    record = claims + "\n" + str(image.info.get("xmp", "")) + "\n" + str(image.info.get("XML:com.adobe.xmp", ""))
    action = None
    if re.search("compositeWithTrainedAlgorithmicMedia|trainedAlgorithmicMediaComposite|compositeSynthetic", record, re.I):
        action = "AI composite"
    elif re.search("trainedAlgorithmicMedia", record, re.I):
        action = "AI generation"
    elif "Lensora:" in software:
        action = software
    return dict(source=source, via=origin, credentials=state, software=software, camera=camera, action=action)


@lru_cache(maxsize=2)
def detector(name):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return ort.InferenceSession(str(ROOT / f"{name}.onnx"), options, providers=["CPUExecutionProvider"])


def center(image, side, size, method):
    scale = side / min(image.size)
    w,h = [round(n*scale) for n in image.size]
    x,y = (w-size)//2, (h-size)//2
    # Use a source rectangle for extreme panoramas to bound allocations.
    if max(w,h) > 4096:
        box = (x/scale, y/scale, (x+size)/scale, (y+size)/scale)
        return image.resize((size,size), method, box=box)
    return image.resize((w,h),method).crop((x,y,x+size,y+size))


def infer_logit(name, key, pixels):
    tensor = np.ascontiguousarray(pixels.transpose(2,0,1)[None], dtype=np.float32)
    logit = detector(name).run(["logits"], {key:tensor})[0].item()
    if not math.isfinite(logit):
        raise ValueError("Non-finite detector output")
    return logit


def percent(logit):
    return round(100/(1+math.exp(-max(-60,logit))),3)


def smaug(image, offset=.5):
    side = max(528, min(576, *image.size))
    method = Image.Resampling.LANCZOS if min(image.size) > side else Image.Resampling.BICUBIC
    if offset==.5:
        crop = center(image, side, 528, method)
    else:
        factor = side/min(image.size)
        w,h = [round(n*factor) for n in image.size]
        x = int((w-528)*(offset if w>=h else .5))
        y = int((h-528)*(.5 if w>=h else offset))
        crop = image.resize((w,h),method).crop((x,y,x+528,y+528))
    return infer_logit("smaug","pixels",np.float32(crop)/255)


def detectra(image, side=440):
    crop = center(image, side, 384, Image.Resampling.BILINEAR)
    pixels = (np.float32(crop)/255 - np.float32([.485,.456,.406])) / np.float32([.229,.224,.225])
    # Published Platt scaling for s-gehring/detectra-openfake.
    return percent(.552*infer_logit("detectra","pixel_values",pixels)+.1933)


def classify(image):
    """Keep the model scores independent so disagreement is visible."""
    scores = {"Detectra":None, "Smaug":None}
    tiles = []
    w,h = image.size
    try:
        scores["Detectra"] = detectra(image)
    except Exception:
        logging.exception("Detectra unavailable")
    try:
        middle = smaug(image)
        scores["Smaug"] = percent(middle)
    except Exception:
        logging.exception("Smaug unavailable")
    # Recheck disagreement at other scales. Never average one detector with the other.
    if None not in scores.values() and max(w,h) <= 4*min(w,h):
        d,s = scores["Detectra"],scores["Smaug"]
        try:
            if d < 95 and max(d,s) >= 50:
                scores["Detectra"] = max(d, detectra(image,576), detectra(image,768))
            if d >= 85 and s < 50:
                scores["Smaug"] = percent((middle+smaug(image,0)+smaug(image,1))/3)
        except Exception:
            logging.exception("Additional views unavailable")
    if min(w,h) >= 384 and scores["Detectra"] is not None:
        try:
            tiles = [detectra(image.crop((w*x//4,h*y//4,w*(x+2)//4,h*(y+2)//4)))
                     for y in range(3) for x in range(3)]
        except Exception:
            logging.exception("Regional review unavailable")
    return {"scores":scores,"tiles":tiles}


def verdict(meta, scores, tiles, size):
    """Provenance, pixel scores and edit hints describe different things."""
    if meta["action"] == "AI composite":
        return "edited", "AI edits declared", "The file records a mix of AI and other content. Check its credentials."
    if meta["action"] == "AI generation":
        return "declared", "AI generation declared", "The file identifies AI generation. Check the credential status in the report."
    if meta["action"] and meta["action"].startswith("Lensora:"):
        return "edited", "Edited in Lensora", "This copy records an edit. Scan the original to check how it was made."
    if None in scores.values():
        return "unknown", "Analysis incomplete", "A detector is unavailable. Run setup to check the model files."
    if min(size) < 192 or max(size) > 4*min(size):
        return "unknown", "Inconclusive", "This image is too small or unusually shaped for reliable detection."
    low, high = sorted(scores.values())
    if low >= 50 and high >= 85:
        return "synthetic", "Likely AI-generated", "Both detectors found patterns associated with generated images."
    if low >= 50:
        return "mixed", "Possible AI generation", "Both scores lean toward AI, but the evidence is limited."
    if meta["source"]:
        return "edited", "AI tool mentioned", "The file names an AI tool. This may indicate editing or generation."
    if high >= 50:
        return "mixed", "Mixed AI signals", "The evidence is uneven. Check the scores and the original file."
    if any(t >= 95 for t in tiles):
        return "edited", "Review possible edits", "Some regions have strong AI signals. Inspect the heatmap."
    if high <= 15:
        return "low", "Low AI signal", "Both scores are low. This cannot confirm a photo is genuine."
    return "unknown", "Inconclusive", "There is too little evidence to determine how this image was made."
