# AI detector

Double-click **Start AI detector.cmd** in Windows. If the server is already running, open [the studio](http://127.0.0.1:8080/). Default checks and edits run locally on the host CPU. **The Detectra model is licensed for noncommercial use only.**

For a new Windows installation, install [uv](https://docs.astral.sh/uv/), Node.js 22.12+ with npm and curl. Double-click **setup.cmd**. Setup installs Python 3.12, downloads and verifies about 760 MB of models, and builds the website. The Git repository excludes generated files and models.

**Phone:** Connect both devices to trusted home Wi-Fi. In the desktop header choose **Open on phone → Enable phone access**. Scan the QR code and upload from your phone. Keep the host running. Access lasts up to an hour or until turned off in the same dialog. Anyone with the code can use this server. HTTP traffic is unencrypted; avoid public Wi-Fi. A firewall or router may block the connection.

## Tools

Choose a tool before uploading, dropping, pasting or trying a sample. Use a still JPEG, PNG, WebP, HEIC/HEIF or AVIF, up to 25 MiB and 25 megapixels, 32–12,000 pixels per side.

- **Detect AI** shows a plain-language result and a short reason. Open **View full report → Technical details** for the two detector scores. These scores cannot establish authenticity. Compression, edits, screenshots, illustrations and new generators can mislead both detectors.
- **How results are chosen:** The app checks for recorded AI generation or edits first. For images without a recorded AI action, “Likely AI-generated” requires both scores at or above 50% and at least one at 85% or above. If the higher initial score is above 15% and below 50%, the app also checks a wider crop. “Likely a real photo” requires both scores below 40%, at least one at or below 15%, and either a camera model or nine checked areas. A known AI tool, a flagged area or a prior edit in this app prevents that verdict. Conflicting results can say “Hard to tell.”
- **Heatmap** uses nine overlapping Detectra crops for images at least 384 pixels on each side. Scores at or above 95% flag areas for review. They cannot prove where edits were made.
- **Full report** shows camera, software and AI source hints from metadata and embedded C2PA claims. These can be missing or misleading. Check validation status before relying on claims. The JSON report can include sensitive metadata.
- **Restore** adjusts detail, color and lighting. **Humanise** adjusts color intensity, lighting, local contrast and grain. Both editors offer face reconstruction for up to three faces and a brush to remove objects. Turn other sliders to zero for brush-only edits. Reconstructed details can change identity or differ from the original. Exact recovery requires the original or editing history.
- **Compare** by dragging the divider. Save your edited PNG before switching tools. Keep the original for its embedded credentials, color profile and metadata. The 8-bit output contains an AI detector software tag.

History holds up to eight recent inputs in this browser tab and clears on refresh. Uploads may use temporary server files. Images are sent again to the host when applying edits.

## Optional second opinion

[DeepAI](https://deepai.org/ai-image-detector) identifies TruthScan as its provider. **Get a second opinion** lets you open DeepAI separately without transferring the image. To compare inside the desktop app, set `TRUTHSCAN_API_KEY` in the host's environment using a key from [your TruthScan account](https://truthscan.com/account), then restart the server. Keep the key out of source control and browser code.

**Send image to TruthScan** shares the original file (1 KB–10 MB), including embedded metadata, with TruthScan and its storage provider. Only use images you have permission to share. Successful checks consume credits. A timeout can occur after submission; check the account before retrying. The result and available explanation appear separately from the local analysis. The [documented API](https://truthscan.com/api-documentation/image.md) uses the final classification, which can include edits. Results may differ from DeepAI’s website.

## Models

- [Smaug by Abacus.AI](https://huggingface.co/abacusai/Smaug-AI-Image-Detector), [quantized ONNX conversion by 21amd21](https://huggingface.co/21amd21/smaug-ai-image-detector-web), Apache-2.0. Uses a 528 px center crop. When Detectra scores at least 85% and Smaug scores below 50%, AI detector averages Smaug logits from three crops along the long side.
- [Detectra OpenFake by s-gehring](https://huggingface.co/s-gehring/detectra-openfake), [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Uses normalized 384 px center crops with published Platt scaling. With elevated scores it can repeat at two larger scales and retain the highest reading. Detectra v3 by TensorFold. Community Forensics by Jeongsoo Park and Andrew Owens. [OpenFake](https://arxiv.org/abs/2509.09495) by Victor Livernoche, Akshatha Arodi, Andreea Musulan, Zachary Yang, Adam Salvail, Gaétan Marceau Caron, Jean-François Godbout and Reihaneh Rabbany. The checkpoint is unmodified. Improved using Qwen: training included synthetic data from Qwen-Image 2.1 and 2.1 Turbo.
- [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), [GFPGAN](https://github.com/TencentARC/GFPGAN) via [FaceFusion](https://huggingface.co/facefusion/models-3.0.0), and [LaMa](https://huggingface.co/Carve/LaMa-ONNX). See `download.py` for checksums.

The [lake](https://images.unsplash.com/photo-1501785888041-af3ef285b470) and [portrait](https://images.unsplash.com/photo-1526510747491-58f928ec870f) samples are cropped and resized under the [Unsplash License](https://unsplash.com/license). UI: Inter and Lucide icons.

## Development

Run from this directory. `npm ci` restores build and browser-test dependencies. After frontend changes rebuild with `npm run build`. Restart the local server after backend changes. Use a single worker.

With the Python environment activated, the studio running and Google Chrome installed:

```sh
uv pip install pytest==9.2.0 httpx==0.29.0
python -m pytest -q
npm ci
npx playwright install webkit
npm test
```
