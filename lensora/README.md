# Lensora

Lensora is a local image studio for desktop and mobile browsers. The host computer runs all models on its CPU. No API keys, cloud inference, database or sign-in are needed.

## Open the studio

On the configured Windows computer, double-click **Start Lensora.cmd** or open [http://127.0.0.1:8080](http://127.0.0.1:8080) if it is already running. Keep the server running while you work. The first analysis loads the classifier and can take several seconds.

**Phone:** On a trusted home Wi‑Fi network, select **Open on phone → Enable phone access** in the desktop header. Scan the code with your phone's camera. Your phone gets its own session; upload a photo directly from the phone. Return to **Open on phone** to turn access off. Closing the dialog leaves access enabled for up to one hour. Stopping the server ends access.

Phone mode opens an additional local port, with a random access code and a temporary browser cookie. Anyone with the QR code can use the server. Local HTTP is unencrypted. Avoid public networks and never share or publish the code. Wi‑Fi client isolation, a VPN or a firewall may prevent a connection. No firewall rules are changed by Lensora. The project is intended for personal local use; it has no public deployment or multi-user account system.

## Workflow

1. Choose **Upload image**, drag a file in, paste an image, or try a sample. Supported still formats: JPEG, PNG, WebP, HEIC/HEIF and AVIF. Limits: 25 MiB, 25 megapixels, 32–12,000 pixels per side. The initial lake report is a precomputed analysis of the bundled JPEG. Uploading any image, including a copy of that JPEG, runs fresh inference.
2. In **Detect**, check the displayed model estimate, turn on the regional heatmap, and open **View full report** to inspect evidence or download JSON.
3. In **Restore**, tune detail, lighting and color. In **Humanise**, tune texture, lighting and saturation. Both tools offer optional face reconstruction and a brush for removing objects. Use a small selection that includes the whole object and its shadow. Set the other sliders to zero to limit the edit to the mask.
4. Apply the edit, then slide the divider to compare. **Download PNG** saves the edited pixels at the original oriented dimensions. **Adjust again** reuses the original. Changing tabs or selecting another photo discards the current edit. Save your result first.
5. **History** contains up to eight recent inputs in the current tab. Reload to clear the session. The server accepts the input again on each edit, may use temporary multipart files, and does not keep a photo library.

## How to interpret the results

- **Detection** uses the [Ateeqq SigLIP classifier](https://huggingface.co/Ateeqq/ai-vs-human-image-detector) and averages its original and horizontally flipped scores. These are uncalibrated model estimates. The model card reports overfitting concerns. False positives and missed AI edits are possible. The app displays an inconclusive verdict for uncertain or conflicting views, small inputs, and strong disagreement with the median crop score. No independent accuracy benchmark is claimed.
- **Regional review** scores nine overlapping half-width, half-height crops, blends them into a heatmap, and flags scores of 80% or higher. This is a heuristic for review, with no pixel-level proof of manipulation. Crops are disabled below 192 pixels on either side. The classifier inspects a preview capped at 2,048 pixels on its longest side.
- **Source identification** looks for known generator or workflow names in metadata and embedded C2PA claims. Examples include OpenAI/DALL·E, Gemini, Midjourney, Stable Diffusion, Firefly and Leonardo AI. Metadata is editable, often missing and sometimes mentions a tool only in a prompt. No vendor watermark service is queried. The report lists C2PA validation separately. Camera and software fields may be sensitive.
- **Restoration** combines edge-aware smoothing, sharpening, tonal and chroma adjustments, optional [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) face detection and [GFPGAN](https://github.com/TencentARC/GFPGAN) reconstruction for up to three faces. The brush uses [LaMa](https://huggingface.co/Carve/LaMa-ONNX) inpainting. Inferred features or backgrounds may differ from the original. Exact recovery requires the original or recoverable edit history.
- **Humanisation** softens highlights, reduces intense chroma and adds detail and fine grain. Optional reconstruction can change identity or introduce artifacts. No detector result is guaranteed. Outputs are 8-bit PNGs with a Lensora software tag; keep the original for its credentials, metadata, color profile and higher bit depth.

## Fresh installation

Use Node.js 22.12+ or 24+, npm, `curl` and [uv](https://docs.astral.sh/uv/). On Windows run **setup.cmd**, then **Start Lensora.cmd**. Setup downloads Python dependencies and approximately 920 MB of verified model files. Allow several GB of free disk space. Generated files, environments and weights are ignored by Git.

For Linux, from the `lensora` directory:

```sh
uv venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.txt --torch-backend cpu
.venv/bin/python download.py
npm ci
npm run build
.venv/bin/python -m uvicorn server:app --host 127.0.0.1 --port 8080 --no-proxy-headers --no-access-log
```

For development, run `npm run dev` alongside the API. Rebuild with `npm run build` after frontend edits. Restart the server after Python changes. Use one server worker; processing is serialized to bound model memory.

## Tests

From this directory with the Python environment activated:

```sh
python -m pytest -q
```

With the built app running at port 8080 and Google Chrome installed:

```sh
npx playwright install webkit
npm test
```

The tests exercise image decoding, metadata, access control, error paths, PNG exports, layout at phone and desktop widths, upload, analysis, the report, brush removal, face refinement, comparison and downloads. Mobile tests use Playwright WebKit emulation. Physical phone and router behavior depend on your network.

## Credits

Model URLs and SHA-256 checksums are in `download.py`. GFPGAN 1.4 uses the [FaceFusion ONNX conversion](https://huggingface.co/facefusion/models-3.0.0). Check upstream licenses and training-data terms before distributing weights or offering a commercial service. UI: Inter and Lucide icons. Sample photos are cropped and resized from Unsplash under the [Unsplash License](https://unsplash.com/license):
[lake](https://images.unsplash.com/photo-1501785888041-af3ef285b470),
[portrait](https://images.unsplash.com/photo-1526510747491-58f928ec870f),
[city](https://images.unsplash.com/photo-1519608487953-e999c86e7455),
[pug](https://images.unsplash.com/photo-1517849845537-4d257902454a),
[road](https://images.unsplash.com/photo-1500530855697-b586d89ba3ee),
[night sky](https://images.unsplash.com/photo-1519681393784-d120267933ba).
