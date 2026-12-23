from io import BytesIO
import json
import logging
import re

import c2pa
import numpy as np

from forensics import scan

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
    camera = str(exif.get(272, ""))[:64].strip("\0 ")
    settings = exif.get_ifd(34665)
    capture = {}
    for tag,name in ((33434,"Exposure time"),(33437,"Aperture"),(34855,"ISO"),(37386,"Focal length")):
        try:
            value = float(settings.get(tag,exif.get(tag)))
            if 0 < value < 1_000_000:
                capture[name] = {"Exposure time":f"{value:g} s", "Aperture":f"f/{value:g}",
                                 "ISO":f"{value:g}", "Focal length":f"{value:g} mm"}[name]
        except (TypeError,ValueError,ZeroDivisionError,OverflowError):
            continue
    software = str(exif.get(305) or image.info.get("Software", ""))[:90]
    texts = [str(exif.get(270, "")), str(settings.get(37510, ""))]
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
    elif software.startswith(("AI detector:", "Lensora:")):
        # Preserve the original software tag in the report for older exports.
        action = software.replace("Lensora:", "AI detector:", 1)
    return dict(source=source, via=origin, credentials=state, software=software, camera=camera,
                capture=capture, action=action)


def classify(image):
    unavailable = dict(scores={"Overall":None},tiles=[],factors={})
    if min(image.size) < 192 or max(image.size) > 4*min(image.size):
        return unavailable
    try:
        rgb = np.asarray(image)
        if max(np.ptp(rgb[::4,::4],axis=(0,1))) < 8:
            return dict(unavailable,flat=True)
        return scan(rgb)
    except (OSError,ValueError,KeyError,IndexError):
        logging.exception("Local detector unavailable")
        return unavailable


REGION_THRESHOLD = 95


def region_hint(tiles):
    """Describe the strongest crop without guessing what it contains."""
    if not tiles or max(tiles) < REGION_THRESHOLD:
        return ""
    positions = ("top left", "top center", "top right", "middle left", "center",
                 "middle right", "bottom left", "bottom center", "bottom right")
    if tiles.count(max(tiles)) > 1:
        return " Several areas showed strong signs of AI."
    return f" The strongest signs were in the {positions[tiles.index(max(tiles))]}."


def verdict(meta, scores, tiles, size, factors=None, flat=False):
    """Explain the evidence for this copy separately from its editing history."""
    if meta["action"] == "AI composite":
        return "edited", "AI-edited image", "The file says AI changed part of this image. The rest may come from a camera."
    if meta["action"] == "AI generation":
        reason = "The file’s history says AI created this image."
        if (scores["Overall"] or 0) >= 75:
            reason += " The image patterns also point to AI."
        return "declared", "Likely AI-generated", reason
    if min(size) < 192:
        return "unknown", "Too small to tell", "This image is too small to check fine details. Try a larger copy."
    if max(size) > 4*min(size):
        return "unknown", "Hard to tell", "This image is so wide or tall that the checks cover too little of it."
    if flat:
        return "unknown", "Hard to tell", "This image has too little visible detail to compare with a photo."
    score = scores["Overall"]
    if score is None:
        return "unknown", "Analysis incomplete", "The local detector couldn’t run. Check the model file and try again."
    hint = region_hint(tiles)
    factors = factors or {}
    side = 1 if score >= 50 else -1
    clues = sorted((key for key in factors if side*factors[key] > .05),
                   key=lambda key:side*factors[key],reverse=True)
    names = {"Grain":"the grain", "Color":"the color patterns", "Edges":"the edges",
             "Fine detail":"the fine textures", "Repeating patterns":"the repeating pixel patterns"}
    subject = " and ".join(names[k] for k in clues[:2]) or "the image patterns"
    reference = "AI-generated images" if score >= 50 else "camera photos"
    reason = f"The detector matched {subject} more closely to {reference}."
    strong_conflict = (min(scores.values()) <= 15 and max(scores.values()) >= 85)
    capture_record = meta.get("camera") and len(meta.get("capture",{})) >= 2
    if capture_record and not meta["source"] and not meta["action"] and score >= 75:
        return "mixed", "Hard to tell", "The file lists a camera and shooting settings, but the image patterns suggest AI. The photo may have been edited."
    if score >= 75 and not strong_conflict:
        if meta["source"]:
            reason += f" The file also mentions {meta['source']}."
        elif tiles and min(tiles) >= REGION_THRESHOLD:
            reason += f" All {len(tiles)} areas showed strong signs of AI."
        else:
            reason += hint
        return "synthetic", "Likely AI-generated", reason
    if meta["source"]:
        return "edited", "AI tool mentioned", f"The file mentions {meta['source']}. That alone can’t tell us who made the original."
    if (meta["action"] or "").startswith("AI detector:"):
        return "edited", "Edited image", "Editing can hide clues about how this image was made. Check the original if you have it."
    if strong_conflict:
        return "mixed", "Hard to tell", "The small details and the picture as a whole point to different answers." + hint
    if not hint and (score <= 25 or (capture_record and score < 50)):
        if capture_record:
            reason += " The file also records the camera and how the shot was taken."
        elif meta.get("camera"):
            reason += " The file also lists the camera model."
        elif tiles:
            reason += " None of the 9 areas we checked stood out."
        return "photo", "Likely a real photo", reason
    if hint and score < 50:
        return "mixed", "Hard to tell", "Some areas look more like AI than the rest of the image." + hint
    if factors:
        towards_ai = max(factors,key=factors.get)
        towards_photo = min(factors,key=factors.get)
        if factors[towards_ai] > .2 and factors[towards_photo] < -.2:
            return "unknown", "Hard to tell", (f"We found signs of AI in {names[towards_ai]}, "
                                                f"but {names[towards_photo]} looked more like a photo.")
    return "unknown", "Hard to tell", "This image shares patterns with both camera photos and AI images. Try the original file if you have it."
