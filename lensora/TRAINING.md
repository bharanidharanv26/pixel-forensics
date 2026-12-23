# Training and evaluating AI detector

The website includes `detector.npz` and can run without the training environment. The file contains numeric tree nodes, feature groups, calibration coefficients and split counts. It contains no training images. The training code uses LightGBM and scikit-learn with fresh parameters. Inference uses NumPy and OpenCV. The detector has no dependency on a hosted API, teacher model or pretrained network.

## Method

`forensics.py` measures 208 features per view: color variation, edge strength, differences between blurred and sharp views, correlations at several pixel spacings, frequency bands and grain. One ensemble learns from native-resolution crops and randomly resampled or JPEG-compressed crops. The other sees a 128 × 128 view of the whole image. Both classes receive the same augmentation procedure. Filenames, dimensions, format and EXIF fields are excluded from the learned features.

Training excludes images with a side below 192 pixels or an aspect ratio above 4:1. A 64-bit fingerprint of low-frequency image content groups likely copies. Repeated groups are discarded before the seeded 80/10/10 split. This can miss near duplicates or group unrelated images. All views of an image stay in the same split. A logistic regression fitted on the calibration split combines the two ensemble outputs. The internal holdout in `train.py` uses one original crop. `rebuild.py` then recalibrates with the same views as the application: up to nine native crops and the whole image. The evaluation script runs the full application rules.

The report shows which measurements influenced the prediction. Every tree starts at its root score. At each split we assign the change in score to the feature used for that split. These changes add up to the model output relative to its starting value. They explain a prediction, not what happened when the file was created.

The app treats recorded AI generation and AI edits as separate claims. For eligible images without those claims, scores of 75 or higher favor generation and scores of 25 or lower favor a camera photo. Strong conflicts between views, camera records, known edits, local flags and AI tool mentions can change or withhold the verdict. A camera model and at least two shooting settings can support a photo verdict when the overall score is below 50. File tags can be changed. A low score cannot verify that a scene happened. Scores are on a 0–100 scale and are not calibrated for every camera, generator or platform.

## Results for the included detector

SHA-256 of `detector.npz`: `7841f07b05fcc97a2876f15e92b0b8a534ca4cd9cdbaef566547d95d2006f0a2`.

Of 26,171 extracted examples, 25,190 remained after removing repeated fingerprint groups. The trees were trained on 9,542 photo and 10,610 AI examples. Calibration used another 1,208 photos and 1,311 AI images. The remaining 2,519 were reserved for an internal check. Some source files had JPEG warnings during decoding. Labels come from dataset publishers and have not all been independently verified.

These are end-to-end decisions including the abstention rules. “Review” combines uncertain and edit-only results. The app's training sources have different resizing, compression and subject distributions. Performance dropped on outside examples. Do not use the result alone to accuse someone of manipulation, establish identity or verify evidence.

| Evaluation | Actual class | Called photo | Called AI | Review |
|---|---|---:|---:|---:|
| julienlucas test | Photo | 374 | 23 | 103 |
| julienlucas test | AI | 74 | 533 | 226 |
| OpenFake fresh sample | Photo | 27 | 8 | 10 |
| OpenFake fresh sample | AI | 14 | 30 | 16 |

The first evaluation excluded 667 repeated fingerprints from 2,000 rows, including overlaps with the feature cache. We used this set during development. The fresh sample used the first 30 available examples per class per configuration in OpenFake `core` and `reddit` test rows 600–699 via the Hugging Face dataset viewer. Of 109 retrieved images, 105 were supported. These were JPEG versions and may differ from original files. The raw score at a fixed 50 threshold got 70 of 105 correct; the website issued 57 correct decisions, 22 wrong decisions and 26 reviews. This sample is too small for broad accuracy claims.

For comparison, on a separate development sample of 94 OpenFake images (same procedure, up to 25 per class per configuration from rows 400–499), this model's raw binary score got 68 right. The previous version's Smaug and Detectra scores got 83 and 78 right respectively at the same threshold. The new model's website decisions were 53 correct, 10 wrong and 31 reviews. Source independence has been achieved; superiority over other detectors has not.

## Reproduce a model

From the `lensora` directory in PowerShell, install [uv](https://docs.astral.sh/uv/) and curl. The following optional workflow downloads approximately 6 GB of public datasets into `training-data` and writes a separate `candidate.npz`. Review the source terms before downloading. Use one worker on low-memory systems.

```powershell
uv venv --python 3.12 .training
uv pip install --python .training/Scripts/python.exe -r training-requirements.txt
.training/Scripts/python.exe rebuild.py --workers 3
```

`rebuild.py` pins the source revisions, filenames, labels and splits. It reuses cached inputs and features on a second run. Use a fresh `--data` directory after changing the features. Minor numerical differences can occur across platforms and library versions. The published detector stays in place until you deliberately replace `detector.npz` and restart the server.

To train with images you have permission to use, put originals in `training-data/my-train/real` and `training-data/my-train/ai`. Put unrelated test images in `training-data/my-test/real` and `training-data/my-test/ai`. Keep entire photographers, scenes, generators and all copies of the same image together. Use thousands of varied examples per class, with similar formats and resolutions in both classes. JPEG, PNG and WebP are accepted in folders.

```powershell
.training/Scripts/python.exe prepare.py training-data/my-train --output training-data/features
.training/Scripts/python.exe train.py training-data/features/my-train.npz --output training-data/custom.npz
.training/Scripts/python.exe evaluate.py training-data/my-test --exclude training-data/features/my-train.npz --model training-data/custom.npz
```

## Data credits

The following links identify the source datasets and the licenses listed by their publishers. Images were decoded into measurements and augmented locally. No source dataset is redistributed. Check underlying image rights, license terms and attribution obligations before commercial distribution.

- [julienlucas, Midjourney, DALL-E, Stable Diffusion & Nano Banana Pro vs Real Images, 2026](https://huggingface.co/datasets/julienlucas/midjourney-dalle-sd-nanobananapro-dataset), MIT. Nine training shards; the two test shards are reserved for evaluation.
- [Parvesh Rawal, AI-vs-Real, 2025](https://huggingface.co/datasets/Parveshiiii/AI-vs-Real), MIT, training shards 0 and 1.
- [SaunakSS, Nano Banana Synthetic Images 1500](https://huggingface.co/datasets/SaunakSS/nano-banana-synthetic-images-1500), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- [FineDet, Open Images V7 boxed subset](https://huggingface.co/datasets/finedet/openimages), CC BY 4.0, first training shard. [Open Images](https://storage.googleapis.com/openimages/web/index.html) by Google and contributors. This pre-generative-AI photo collection is used as a proxy for camera images; it may contain edits or illustrations.
- [LucasFang et al., FLUX-Reason-6M](https://huggingface.co/datasets/LucasFang/FLUX-Reason-6M), Apache 2.0, first Aesthetics-Part01 shard.
- Separate evaluation only: [OpenFake by Livernoche et al.](https://huggingface.co/datasets/ComplexDataLab/OpenFake), [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). No OpenFake examples or predictions from previous detectors are used for fitting or calibration.
