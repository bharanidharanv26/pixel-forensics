"""Optional second opinion via https://truthscan.com/api-documentation/image.md."""
import time
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException

API = "https://detect-image.truthscan.com"
LABELS = {
    "Real": "Likely a real photo",
    "AI Generated": "Likely AI-generated",
    "AI Edited": "Likely edited with AI",
    "Digitally Edited": "Likely digitally edited",
}


def interpretation(details):
    # The top-level score can still be low for an AI edit. Use the final label.
    label = LABELS.get(details.get("final_result"))
    if details.get("is_valid") is False or not label:
        return {"label": "Hard to tell", "reason": "TruthScan couldn’t give a clear result."}
    analysis = details.get("analysis_results") or {}
    reason = analysis.get("detailedReasoning") if isinstance(analysis, dict) else None
    if not isinstance(reason, str) or not reason.strip():
        reason = {
            1: "TruthScan based this result on information saved in the file.",
            2: "TruthScan checked the file information and text in the image.",
            3: "TruthScan checked the file information, text and visual patterns.",
        }.get(details.get("detection_step"), "TruthScan didn’t provide a reason.")
    return {"label": label, "reason": reason.strip()[:1000]}


def compare(client, data, extension, mime, key):
    upload = client.get(API + "/get-presigned-url", params={"file_name": "image." + extension},
                        headers={"apikey": key}).raise_for_status().json()
    target = upload["presigned_url"]
    url = urlsplit(target)
    if url.scheme != "https" or not (url.hostname or "").endswith(".digitaloceanspaces.com"):
        raise ValueError("Unexpected upload destination")
    client.put(target, content=data, headers={"Content-Type": mime, "x-amz-acl": "private"}).raise_for_status()
    job = client.post(API + "/detect", json={
        "key": key, "url": "https://ai-image-detector-prod.nyc3.digitaloceanspaces.com/" + upload["file_path"],
        "generate_preview": False, "generate_heatmap": False, "generate_analysis_details": True,
    }).raise_for_status().json()
    # A completed verdict can precede its explanation. Give that a few more seconds.
    deadline = time.monotonic() + 45
    details = None
    while time.monotonic() < deadline:
        item = client.post(API + "/query", json={"id": job["id"]}).raise_for_status().json()
        if item["status"] == "done":
            if details is None:
                deadline = min(deadline, time.monotonic() + 5)
            details = item.get("result_details") or {}
            if details.get("analysis_results_status") not in ("pending", "processing"):
                break
        elif item["status"] in ("error", "failed"):
            raise ValueError("Detection failed")
        time.sleep(1)
    if details is None:
        raise HTTPException(504, "TruthScan is still processing. Check your account before spending more credits.")
    return interpretation(details)


def scan(data, extension, mime, key):
    try:
        with httpx.Client(timeout=15, follow_redirects=False, trust_env=False) as client:
            return compare(client, data, extension, mime, key)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401, 402, 403, 429):
            raise HTTPException(503, "Check your TruthScan key, credits and usage limits.") from None
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        pass
    raise HTTPException(502, "TruthScan didn’t return a result. Check your account before trying again.")
