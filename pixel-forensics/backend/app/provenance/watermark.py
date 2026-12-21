"""Optional, consent-gated Google Imagen watermark check."""

import base64
import os
import re


def predict(raw):
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    credentials, project = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    project = os.environ.get("GOOGLE_CLOUD_PROJECT") or project
    region = os.environ.get("GOOGLE_CLOUD_LOCATION") or "us-central1"
    if not re.fullmatch("[a-z0-9-]+", region) or not re.fullmatch("[a-z0-9-]+", project or ""):
        raise ValueError("Invalid provider configuration")
    url = f"https://{region}-aiplatform.googleapis.com/v1/projects/{project}/locations/{region}/publishers/google/models/imageverification@001:predict"
    body = {
        "instances": [{"image": {"bytesBase64Encoded": base64.b64encode(raw).decode("ascii")}}],
        "parameters": {"watermarkVerification": True},
    }
    with AuthorizedSession(credentials) as client:
        r = client.post(url, json=body, timeout=40, allow_redirects=False)
        r.raise_for_status()
        return r.json()["predictions"][0]["decision"]


def verify(raw, consent):
    if os.getenv("ENABLE_GOOGLE") != "1":
        return "Verification unsupported"
    if not consent:
        return "Not requested"
    if len(raw) > 10_000_000:
        return "Verification unsupported · Google upload limit"
    try:
        return {"ACCEPT": "Google watermark detected", "REJECT": "Google watermark not detected"}.get(
            predict(raw), "Verification inconclusive"
        )
    except Exception:
        return "Verification inconclusive"
