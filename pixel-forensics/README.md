# Pixel Forensics


Upload an image, investigate possible traces of AI generation or editing, and correct visible defects on a separate copy. The two phases work without registration, a database or a job queue.

![Direct upload and interactive analysis sample](docs/landing.png)

## Run on this Windows computer

Open [Pixel Forensics](http://127.0.0.1:8000/). If the service has stopped, run this in PowerShell from the project folder:

```powershell
.\run.ps1 -ResearchDetector
```

This workspace already contains the installed dependencies, frontend build and local model snapshots. The optional `-ResearchDetector` switch enables a **noncommercial** experimental classifier. Omit it to rely on metadata, credentials, any configured watermark verification and the five forensic analyses. The classifier made 93 mistakes on 245 evaluation images; see the [engineering report](docs/ENGINEERING_REPORT.md).

## Use the website

1. **Investigate.** Click **Upload image**, drop a file, or choose **Try sample**. Accepts single-frame JPEG, PNG and WebP, up to 20 MiB per image, 12.5 MP and 16–10,000 pixels per side. Use 8-bit inputs. For sensor comparison, open **Scan options** first and select 3–16 distinct, aligned, well-exposed images from one camera at the same dimensions. Limit the combined images to 79 MiB.
2. Read **Why this result?** in the left panel. It names the relevant metadata field, camera, credential, watermark or model scores. **What was generated?** shows any recorded AI action or a saved prompt excerpt when available. A prompt describes a request; a whole-image score cannot identify an altered object. Compare the automatically corrected copy with the slider and choose **Download cleaned PNG**. **Show detailed analysis** opens the five methods. **Source record** exports JSON, including the explanation.
3. **Optional: Manual adjustments.** Brush in blue to select only the areas needing correction. Protect in red to exclude details. Without a blue selection, all unprotected pixels are adjusted. Begin with Conservative. For a blue roof, brush just the damaged parts, protect the trim and windows, keep warmth neutral, and leave color preservation high. Avoid increasing edge clarity where you already see halos.
4. Choose **Restore image** and compare the full-resolution PNG by slider, side by side, or on the amplified difference map. Use **Download restored PNG** and **Download source record**. Keep the original file for any embedded signatures and watermarks. Each correction starts from that original. **New image** or refreshing clears the session.

The browser sends the file once for the estimate and automatic copy, and again for any manual edits. The app does not retain an upload history. Multipart uploads may use temporary server files. The optional Google verification sends the original to Google only when enabled and selected. Review the JSON for sensitive metadata before sharing.

## Fresh installation

Use Node.js 22.12+ or 24, Python 3.12 and [uv](https://docs.astral.sh/uv/). From the project root:

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
uv venv backend/.venv --python 3.12
uv pip install --python backend/.venv/Scripts/python.exe -r backend/requirements.lock
uv pip install --python backend/.venv/Scripts/python.exe -r backend/requirements-ml.txt --torch-backend cpu
.\run.ps1
```

Linux:

```sh
npm --prefix frontend ci
npm --prefix frontend run build
uv venv backend/.venv --python 3.12
uv pip install --python backend/.venv/bin/python -r backend/requirements.lock
uv pip install --python backend/.venv/bin/python -r backend/requirements-ml.txt --torch-backend cpu
ENABLE_DIFFUSION=1 OMP_NUM_THREADS=4 backend/.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --limit-concurrency 16 --no-access-log
```

The server serves the built web app at `http://127.0.0.1:8000/`. Rebuild after UI changes. For development, `npm --prefix frontend run dev` serves the same interface on port 5173 and proxies `/api` to port 8000. Use `docker compose up --build` as an alternative single-service installation. The source archive excludes weights, virtual environments and build products. New installations need network access for dependencies and model downloads.

### Configuration

The optional root `.env` uses the names in `.env.example`. For same-origin hosting leave `VITE_API_URL` empty. For a separate frontend set its API URL at build time and set the server's `FRONTEND_ORIGIN` to the exact browser origin.

- `ENABLE_DIFFUSION=1` runs [Google DDPM CIFAR-10](https://huggingface.co/google/ddpm-cifar10-32) on each scan. The launcher and container enable this. `DDPM_PATH` can point to a local snapshot. Unavailable inference is labeled.
- `ENABLE_DETECTOR=1` enables [Organika/sdxl-detector](https://huggingface.co/Organika/sdxl-detector) under CC BY-NC 3.0. Set `DETECTOR_PATH` for local weights. Keep disabled for commercial hosting.
- `ENABLE_GOOGLE=1` exposes an optional consent checkbox for `imageverification@001`. Configure Google Cloud Application Default Credentials on the server, project, region, Vertex AI permissions and billing. Check vendor availability and terms first. Only supported Google watermarks can be checked. The limit is 10 MB.

For the standalone command-line workflow, `.\inspect-local.ps1 .\frontend\public\range.webp -Diffusion` writes maps, a PNG and JSON/PDF reports to a new `local-output` subdirectory. These files are stored locally until you delete them.

## Verification and hosting

```sh
npm --prefix frontend test
npm --prefix frontend run lint
npm --prefix frontend run build
# From backend, with its virtual environment active:
uv pip install -r requirements-dev.txt
ruff check
python -m pytest -q
# From frontend, with the app running on port 8000:
npx playwright install chromium
node tests/workflow.mjs
```

`CHROME_CHANNEL=chrome` uses an installed Chrome. Set `TEST_DIFFUSION=1` to require measured reconstruction results. Set `TEST_SITE` to exercise another origin. Model unit tests require `ENABLE_DIFFUSION=1`, `ENABLE_NEURAL=1` and model access, including DeepInverse DnCNN.

`render.yaml` defines one web service. Review cost, capacity, HTTPS, upload limits, model licensing and request throttling before making it public. No hosted deployment is included. See the [engineering report](docs/ENGINEERING_REPORT.md) for tests, operating limits and model evaluation.

The example uses an [Unsplash landscape](https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?w=1280&q=88) ([license](https://unsplash.com/license)). The five sample views were computed from `frontend/public/range.webp` using the corresponding analysis code. The camera example shows only the query residual.
