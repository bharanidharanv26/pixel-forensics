import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.public import api
from app.core import config

app = FastAPI(title="Pixel Forensics", version="1.0")
app.include_router(api)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[config.ORIGIN, "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method == "POST" and (
        not request.headers.get("content-length", "").isdigit()
        or int(request.headers["content-length"]) > 80 * 1024**2
    ):
        return JSONResponse({"detail": "Missing length or too large"}, 413)
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


site = Path(os.environ.get("STATIC_DIR", Path(__file__).resolve().parents[2] / "frontend/dist"))
if site.is_dir():
    app.mount("/", StaticFiles(directory=site, html=True), name="site")
