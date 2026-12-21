"""Run separately with pyarrow installed. Never uses provider predictions."""

import io
import json
import sys
from collections import Counter

import numpy as np
import pyarrow.parquet as pq
from PIL import Image

from app.forensic.origin import MODEL, classify


def evaluate(path):
    counts = Counter(TP=0, TN=0, FP=0, FN=0)
    generators = Counter()
    for batch in pq.ParquetFile(path).iter_batches(
        batch_size=8, columns=["image", "is_ai", "generator_model_name"]
    ):
        for row in batch.to_pylist():
            rgb = np.array(Image.open(io.BytesIO(row["image"]["bytes"])).convert("RGB"))
            predicted = classify(rgb)["artificial"] >= 0.90
            counts[("T" if predicted == row["is_ai"] else "F") + ("P" if predicted else "N")] += 1
            generators[str(row["generator_model_name"])] += 1
    print(
        json.dumps(
            dict(
                model=MODEL,
                threshold=0.9,
                dataset="tellif/ai_vs_real_image_semantically_similar_eval · test",
                counts=counts,
                generators=generators,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    evaluate(sys.argv[1])
