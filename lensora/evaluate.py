"""Evaluate the shipped rules including uncertainty on data excluded from fitting."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

import analysis
import forensics
from prepare import batches, fingerprint


def check(data):
    cv2.setNumThreads(1)
    try:
        with Image.open(BytesIO(data)) as src:
            if src.width*src.height > 25_000_000 or getattr(src,"is_animated",False):
                return None
            meta = analysis.evidence(data,src)
            image = ImageOps.exif_transpose(src).convert("RGB")
    except (ValueError, OSError):
        return None
    result = analysis.classify(image)
    kind,label,_ = analysis.verdict(meta,**result,size=image.size)
    if label == "Analysis incomplete":
        raise RuntimeError("Model missing or invalid")
    decision = {"synthetic":"AI", "declared":"AI","photo":"photo"}.get(kind,"review")
    return fingerprint(np.asarray(image)),decision,result["scores"]["Overall"]


def use_model(path):
    forensics.WEIGHTS = path
    forensics.weights.cache_clear()


def evaluate(paths, exclude, workers, model=forensics.WEIGHTS):
    seen = set()
    for path in exclude:
        with np.load(path, allow_pickle=False) as content:
            seen.update(content["keys"])
    counts = Counter()
    with ProcessPoolExecutor(max_workers=workers,initializer=use_model,initargs=(model,)) as pool:
        for path in paths:
            for batch in batches(path):
                results = pool.map(check, (row[0] for row in batch))
                for (_,label), result in zip(batch,results):
                    if result is None:
                        counts["unreadable or unsupported"] += 1
                        continue
                    key,decision,score = result
                    if key in seen:
                        counts["duplicate"] += 1
                        continue
                    seen.add(key)
                    truth = ("photo","AI")[label]
                    counts[truth,decision] += 1
                    if score is not None:
                        counts["raw correct" if (score>=50)==label else "raw incorrect"] += 1
    for truth in ("photo","AI"):
        print(truth, {label:counts[truth,label] for label in ("photo","AI","review")})
    print({key:n for key,n in counts.items() if isinstance(key,str)})


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs",nargs="+",type=Path)
    parser.add_argument("--exclude",nargs="+",type=Path,required=True)
    parser.add_argument("--workers",type=int,default=3)
    parser.add_argument("--model",type=Path,default=forensics.WEIGHTS)
    args=parser.parse_args()
    evaluate(args.inputs,args.exclude,args.workers,args.model)
