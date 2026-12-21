# Pixel Forensics — engineering report

**21 December 2026 · Account-free web application · Tested locally on Windows with CPU inference**

The application has two phases: investigate and restore. React holds the selected file and results in the current tab. FastAPI receives multipart requests, validates image data, streams newline-delimited JSON progress and results, and serves the built interface. There is no login flow, upload library, persistent account data or background queue. The previous account-based build and tests are superseded.

## Verification

| Check | Result |
| --- | --- |
| Python 3.12, optional CPU models enabled | **34 passed.** Includes source explanations, automatic correction, assessment thresholds, partial failures, direct uploads, PRNU with zero, duplicate, insufficient and sufficient references, corruption handling, image formats, mask bounds, source and output hashes, provenance, classifier inference, diffusion and protected pixel checks. The default suite passed 33 with one optional model test skipped. Starlette emitted a TestClient/httpx deprecation warning. |
| React | **5 passed** in Vitest. Direct file selection, invalid files, interactive sample, synchronized zoom and reversible editor state. TypeScript, Vite production build, ESLint and Ruff passed. |
| Chrome | Verified upload without credentials, all five methods, actual diffusion inference, painting a selection, protecting a region, changing brightness, slider, side-by-side comparison, PNG and JSON downloads, original/output digests, switching phases, starting over and using the sample. Verified horizontal fit at 390 px. Tested the FastAPI build and Vite proxy. |
| Source verification | `c2pa-python` 0.39.2 read the [C2PA SDK CA.jpg fixture](https://github.com/contentauth/c2pa-rs/blob/main/sdk/tests/fixtures/CA.jpg) as valid with trust unconfirmed. The unsigned sample had no embedded credential. A mock exercised Google consent, positive response and failure handling. Live Google verification is untested. |
| File workflow | The separate local command produced a PDF, JSON, PNG and visualizations. |

Screenshots: [upload](landing.png), [mobile](mobile.png), [automatic result](quick.png), [findings](results.png), [mask](studio.png), [comparison](compare.png).

## Interpreting the results

| Method | Measurement and limitations |
| --- | --- |
| Noise residual | Subtract a Gaussian blur from floating-point grayscale. Inspect residual, local RMS heatmap, standard deviation, variance and histogram. Grain, texture and real edges all contribute. |
| Frequency | Centered FFT, log magnitude and radial average in 0.005 cycle/pixel bins. Periodic peaks may result from structures, JPEG or normal resizing. |
| Camera sensor (PRNU) | Remove row and column means from the high-pass residual. Use an intensity-weighted fingerprint estimate and normalized correlation with 64-pixel tiles. With fewer than three distinct, usable, aligned references, show the query residual without a match score. Dimensions, exposure and duplicate checks cannot prove alignment or device identity. Real-camera attribution accuracy remains unvalidated. |
| Interpolation | Horizontal/vertical correlations, 9×9 local covariance, four-neighbor prediction error, error by column phase and a magnified center crop. These measurements also respond to periodic textures. |
| Diffusion | [Google DDPM CIFAR-10](https://huggingface.co/google/ddpm-cifar10-32), tested revision `267b167dc01f0e4e61923ea244e8b988f84deb80`. Resize to 32×32, add noise at timestep 200 with seed 42, then take 11 deterministic DDIM steps. Compare the thumbnail and reconstruction with MAE, MSE, PSNR and SSIM. Small local edits may disappear. The studio never receives reconstructed pixels. |

The first four methods and visible quality checks use the native center region, at most 1536×1536. Peripheral problems can be missed. Map colors are scaled per image. The 1280×853 landscape produced DDPM MAE 17.6204, MSE 515.8743, PSNR 21.0054 dB and SSIM 0.71855. With no camera references, PRNU was insufficient. The experimental classifier returned an artificial score of 0.351, displayed as “No clear signs of AI generation.”

When there are no source indicators and model inference is available, scores below 0.50 indicate the non-AI class scored higher, 0.50 to below 0.90 is inconclusive and 0.90 or above flags possible AI generation. Scores are uncalibrated. The evaluation below measures the 0.90 flagging threshold, not the reliability of each display category.

The source assessment considers explicit AI-related terms, credentials, a supported Google watermark response if requested, camera tags and optional independent model output. A camera tag cannot exclude later edits. Free text may be misleading. Camera tags and conflicting model evidence lead to an inconclusive assessment in the absence of more specific source statements. Classical signals do not cast votes on a binary origin verdict.

The left panel and JSON record explain the result using the original file. The app tracks which field contained an AI term, distinguishes a declared composite from a creation action, and quotes an edit description only when attached to an AI-tagged C2PA action. It displays the credential validation status or an editable-metadata caveat. A plain-text prompt excerpt, if shown, describes a requested change. The classifier has no object localization capability. The comparison slider shows the app's own corrections. A Chrome test using a PNG with deliberately added Software and prompt fields verified the explanation path independently of classifier accuracy.

## Independent classifier evaluation

[Organika/sdxl-detector](https://huggingface.co/Organika/sdxl-detector), revision `b37fede8562cb72b89ec201c0987f96ba21b518a`, CC BY-NC 3.0. The published image processor and artificial class softmax were used with a fixed exploratory threshold of 0.90. Evaluated all 245 test examples from [tellif/ai_vs_real_image_semantically_similar_eval](https://huggingface.co/datasets/tellif/ai_vs_real_image_semantically_similar_eval), revision `9d3e9aa2fb5a74820bf00efb6497c401f071d5bf`, spanning 11 generator families. Parquet SHA-256: `582f9e21b712f23eeca69ee2f39a15d9ff77d7697b73302488d4e8c9ead9d152`.

| Dataset label | Flagged | Below threshold |
| --- | ---: | ---: |
| Real (122) | 35 false positives | 87 true negatives |
| Generated (123) | 65 true positives | 58 false negatives |

False-positive rate **28.7%**, false-negative rate **47.2%**, recall **52.8%**, precision **65.0%**, accuracy **62.0%**. The model scores are uncalibrated. A low score does not establish a real photograph. The test set was separate from development fixtures and was never used for fitting or tuning. Third-party training-set overlap cannot be ruled out. These results apply only to this classifier and dataset. They do not validate partial edits, new generators or the combined assessment.

To reproduce, install ML requirements and `pyarrow`, obtain the test Parquet at the stated revision, point `DETECTOR_PATH` at the model snapshot and run `python evaluate.py path/to/test.parquet` in `backend`.

## Restoration and evidence preservation

With `auto_restore: true`, the investigation stream sends the original's assessment, then a separate full-size PNG before delivering the five detailed methods. The automatic preset adjusts smoothing, sharpening, compression correction and shadow or highlight treatment from the visual measurements. It keeps warmth neutral, sets denoiser color preservation to 100 and never reads the origin prediction. Manual edits start from the original. A failed automatic correction leaves the assessment available.

Visible quality checks estimate noise, excess 8-pixel boundary contrast, texture variation, edge ripple, chroma speckling, edge variance and exposure. These are heuristics; inspect the image before changing it. The web editor applies bilateral, median, Gaussian, non-local means or wavelet denoising, selective block smoothing, luminance texture and edge enhancement, local contrast, tone and warmth. It does not redraw objects, change perspective or recover missing scene information. Color conversions, clipping and user adjustments can affect appearance.

Blue selects editable pixels. Red overrides blue. Unselected and protected pixels are copied exactly from the orientation-corrected sRGB working image. Alpha is retained. The web result is a full-resolution PNG. The amplified difference map uses 12× mean absolute channel change. Similarity measurements use a maximum side of 1024 pixels. For the conservative whole-image landscape example, MAE was 0.18763, MSE 0.19317, PSNR 55.2713 dB and SSIM 0.999505. These measure the amount of change; there is no defect-free reference to establish improvement.

The tab retains the original bytes. A separate PNG records a derivative notice, source SHA-256, recognized AI terms, available C2PA status and issuer actions, and adjustments. The JSON record includes the original metadata subset, watermark result, findings, settings, mask digest when present, timestamp and output digest. A hash links files but does not sign them. Source signatures stay on the original. Hidden watermark readability can change after ordinary editing or re-encoding. There is no watermark removal, source spoofing or optimization against detection systems.

## Operations

- `POST /api/investigate`: `file`, optional repeated `references` and `settings` JSON. `POST /api/restore`: original `file`, `settings` JSON and optional full-size RGB PNG `mask`. The client sends the original again for each correction. `GET /api/capabilities` advertises configuration; `/health` checks liveness. No image lookup or account endpoints exist.
- The request limit is 80 MiB including multipart overhead; each image is limited to 20 MiB and 12.5 MP. Uploads can be spooled to temporary files during processing. Browser refresh or reset discards the interface state. An in-flight calculation may finish after cancellation. The application sets `private, no-store` and does not create a database of images.
- The server permits one active processing stream per process and waits up to 20 seconds for an available slot. Rate limits are in memory: 30 submissions per client address and 120 globally per minute per process. Use a trusted reverse proxy with request limits before parsing, timeouts, HTTPS, restricted logging and quotas for any public deployment. Measure RAM, concurrent request behavior and inference latency before scaling. Base64 responses add memory and network overhead.
- Enable Google only after reviewing privacy, permissions, cost, region and service availability. External submission requires the upload checkbox. The Google service is the only supported watermark verifier. Offline C2PA validation disables remote manifest and OCSP fetching.
- Docker, hosted deployment, GitHub Actions and GPU inference were not run in this workspace. The running service uses loopback on this computer. No internet-facing deployment or hosted account is required for local testing.
