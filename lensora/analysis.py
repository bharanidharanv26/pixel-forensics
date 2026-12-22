from functools import lru_cache
from io import BytesIO
import json
import re

import c2pa
import numpy as np
from PIL import Image

from download import ROOT

SOURCES = {
    "OpenAI / DALL·E": r"openai|chatgpt|dall[·. -]?e\b|gpt-image",
    "Google Gemini": r"gemini|nano banana",
    "Google Imagen": r"google imagen|\bimagen[- ]?\d",
    "Midjourney": r"midjourney",
    "Stable Diffusion": r"stable[- ]?diffusion|\bsdxl\b|stability ai",
    "Adobe Firefly": r"firefly",
    "Leonardo AI": r"leonardo[. ]?ai",
    "FLUX": r"\bflux[.1 ]|black forest labs",
    "ComfyUI": r"comfyui|ksampler",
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
                return state, json.dumps(fields)[:100000]
    except Exception:
        return "Could not verify", ""


def evidence(data, image):
    state, claims = credentials(data, image.get_format_mimetype())
    exif = image.getexif()
    camera = str(exif.get(272, ""))[:64]
    software = str(exif.get(305) or image.info.get("Software", ""))[:90]
    texts = [software, str(exif.get(270, "")), str(exif.get_ifd(34665).get(37510, ""))]
    for key in ("xmp", "XML:com.adobe.xmp", "Software", "parameters", "workflow", "prompt", "Description"):
        value = image.info.get(key)
        if value:
            texts.append(str(value[:65536]))
    text = "\n".join(texts)
    source, origin = None, None
    for record, via in ((claims, "C2PA claim"), (text, "File metadata")):
        for name, pattern in SOURCES.items():
            if re.search(pattern, record, re.I):
                source, origin = name, via
                break
        if source:
            break
    if not source and re.search(r"Steps: \d+, Sampler: .+CFG scale:", text):
        source, origin = "Diffusion workflow", "File metadata"
    record = claims + "\n" + text
    action = None
    if re.search("compositeWithTrainedAlgorithmicMedia|trainedAlgorithmicMediaComposite", record, re.I):
        action = "AI composite"
    elif re.search("trainedAlgorithmicMedia", record, re.I):
        action = "AI generation"
    elif "Lensora:" in software:
        action = software
    return dict(source=source, via=origin, credentials=state, software=software, camera=camera, action=action)


@lru_cache(maxsize=1)
def classifier():
    import torch
    from transformers import SiglipForImageClassification
    torch.set_num_threads(4)
    return SiglipForImageClassification.from_pretrained(ROOT / "detector", local_files_only=True).eval()


def classify(image):
    """Full image plus a mirrored view. Separate crop scores never vote on the global score."""
    import torch
    w, h = image.size
    patches = [image, image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)]
    if min(w, h) >= 192:
        for y in range(3):
            for x in range(3):
                patches.append(image.crop((w*x//4, h*y//4, w*(x+2)//4, h*(y+2)//4)))
    views = np.stack([np.asarray(p.resize((224, 224), Image.Resampling.BILINEAR)) for p in patches])
    batch = torch.from_numpy(views).permute(0, 3, 1, 2) / 127.5 - 1
    model = classifier()
    with torch.inference_mode():
        scores = [v for part in batch.split(4) for v in model(part).logits.softmax(-1)[:, 0].tolist()]
    ai = (scores[0] + scores[1]) / 2
    crops = scores[2:]
    conflict = abs(scores[0] - scores[1]) > .4 or (crops and abs(np.median(crops) - ai) > .7)
    uncertain = bool(conflict) or .2 < ai < .8 or min(w, h) < 128
    return dict(ai=round(ai*100, 4), views=[round(s*100, 3) for s in scores[:2]],
                tiles=[round(s*100, 3) for s in crops], uncertain=uncertain)
