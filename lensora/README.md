# AI detector

Double-click **Start AI detector.cmd** in Windows. If the server is already running, open [the studio](http://127.0.0.1:8080/). All checks and edits run locally on the host CPU. After setup, image processing needs no internet connection or API keys. The detector is trained from scratch and included as `detector.npz`. See [training, evaluation and limitations](TRAINING.md).

For a new Windows installation, install [uv](https://docs.astral.sh/uv/), Node.js 22.12+ with npm and curl. Double-click **setup.cmd**. Setup installs Python 3.12, installs the libraries and builds the website. No model downloads are needed.

**Phone:** Connect both devices to trusted home Wi-Fi. In the desktop header choose **Open on phone → Enable phone access**. Scan the QR code and upload from your phone. Keep the host running. Access lasts up to an hour or until turned off in the same dialog. Anyone with the code can use this server. HTTP traffic is unencrypted; avoid public Wi-Fi. A firewall or router may block the connection.

## Tools

Choose a tool before uploading, dropping, pasting or trying a sample. Use a still JPEG, PNG, WebP, HEIC/HEIF or AVIF, up to 25 MiB and 25 megapixels, 32–12,000 pixels per side.

- **Detect AI** shows a plain-language result and a short reason. The model checks both small details and the whole image. Open **View full report** to see which clues influenced the result. Compression, edits, screenshots, illustrations and new generators can mislead the detector. A score cannot establish authenticity.
- **Show checked areas** marks nine 128-pixel squares at the original resolution for images at least 384 pixels on each side. Scores at or above 95% flag areas for review. They cannot prove where edits were made.
- **Full report** shows camera, software and AI source hints from metadata and embedded C2PA claims. These can be missing or misleading. Check validation status before relying on claims. The JSON report can include sensitive metadata.
- **Restore** adjusts detail, color and lighting. **Humanise** adjusts color intensity, lighting, local contrast and grain. Use **Refine a face** to brush the area to sharpen in green. Use **Remove an object** to mark small objects in purple. Turn the three global sliders to zero for brush-only edits. Exact recovery requires the original or editing history.
- **Compare** by dragging the divider. Save your edited PNG before switching tools. Keep the original for its embedded credentials, color profile and metadata. The 8-bit output contains an AI detector software tag.

History holds up to eight recent inputs in this browser tab and clears on refresh. Uploads may use temporary server files. Images are sent again to the host when applying edits.

## Models

- **Detection** uses the project's own feature extraction, trained tree ensembles, calibration and NumPy inference. No pretrained detector participates in the score. See `forensics.py` and `analysis.py`.
- **Editing** uses NumPy and OpenCV operations on the original pixels. The portrait brush smooths color variation and sharpens existing contours. Object removal blends two inpainting methods using distance from the painted boundary. Large or complex patterns may smudge. The brushes replace automatic face reconstruction and generative filling.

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
