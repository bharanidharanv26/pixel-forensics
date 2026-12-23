"""Prepare labeled images offline. No user uploads or detector predictions are used."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from zipfile import ZipFile

import cv2
import numpy as np

from forensics import SIDE, features, frame, patch


def fingerprint(rgb):
    # Group resized / recompressed copies by a low-frequency image fingerprint.
    thumb = cv2.resize(cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY), (32,32), interpolation=cv2.INTER_AREA)
    dct = cv2.dct(thumb.astype("f"))[:8,:8].ravel()
    return np.packbits(dct > np.median(dct)).tobytes().hex()


def sample(data):
    cv2.setNumThreads(1)
    bgr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if bgr is None or min(bgr.shape[:2]) < 192 or max(bgr.shape[:2]) > 4*min(bgr.shape[:2]):
        return None
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    key = fingerprint(rgb)
    rng = np.random.default_rng(int(key,16))
    x,y = rng.uniform(.25,.75,2)
    original = features(patch(rgb,x,y))
    whole = features(frame(rgb))
    # Simulate sharing apps on both classes, with no class-dependent processing.
    scale = rng.uniform(.48,1.02) if rng.random() < .7 else 1
    side = min(min(rgb.shape[:2]), round(SIDE/scale))
    top = round((rgb.shape[0]-side)*(1-y))
    left = round((rgb.shape[1]-side)*(1-x))
    crop = rgb[top:top+side,left:left+side]
    crop = cv2.resize(crop,(SIDE,SIDE),interpolation=int(rng.choice([1,2,3,4])))
    if rng.random() < .85:
        encoded = cv2.imencode(".jpg",cv2.cvtColor(crop,cv2.COLOR_RGB2BGR),
                               [cv2.IMWRITE_JPEG_QUALITY,int(rng.integers(70,99))])[1]
        crop = cv2.cvtColor(cv2.imdecode(encoded,1),cv2.COLOR_BGR2RGB)
    return key, np.stack((original, features(crop), whole))


def batches(path, fixed_label=None):
    if path.is_dir():
        paths = [(f,label) for label,name in enumerate(("real","ai"))
                 for f in sorted((path/name).rglob("*")) if f.suffix.lower() in (".jpg",".jpeg",".png",".webp")]
        for i in range(0,len(paths),16):
            yield [(f.read_bytes(),label) for f,label in paths[i:i+16]]
    elif path.suffix == ".zip":
        if fixed_label is None:
            raise ValueError("A single-class zip needs --class-name")
        with ZipFile(path) as archive:
            files = [f for f in archive.infolist() if f.filename.lower().endswith((".jpg",".jpeg",".png",".webp"))
                     and 0 < f.file_size <= 25*1024**2]
            for i in range(0,len(files),16):
                yield [(archive.read(f),fixed_label) for f in files[i:i+16]]
    else:
        import pyarrow.parquet as pq
        parquet = pq.ParquetFile(path)
        column = "binary_label" if "binary_label" in parquet.schema.names else "label"
        columns = ["image"] if fixed_label is not None else ["image",column]
        # Both labeled HF datasets encode 0 = generated, 1 = real.
        for batch in parquet.iter_batches(16,columns=columns,use_threads=False):
            rows = []
            for r in batch.to_pylist():
                image = r["image"]
                data = image["bytes"] if isinstance(image,dict) else image
                rows.append((data,fixed_label if fixed_label is not None else 1-int(r[column])))
            yield rows


def prepare(paths, output, workers, fixed_label):
    output.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for path in paths:
            rows = []
            for batch in batches(path,fixed_label):
                results = pool.map(sample, (data for data,_ in batch))
                for (data,label), result in zip(batch, results):
                    if result is not None:
                        rows.append((*result,label))
            if not rows:
                raise ValueError(f"No usable photos in {path}")
            keys,x,y = map(np.asarray,zip(*rows))
            np.savez(output/(path.stem+".npz"), keys=keys, x=x, y=y)
            print(path.name, "real, AI:", np.bincount(y,minlength=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs",nargs="+",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--workers",type=int,default=3)
    parser.add_argument("--class-name",choices=("ai","real"),help="For single-class parquet/zip only")
    args = parser.parse_args()
    prepare(args.inputs,args.output,args.workers,{"ai":1,"real":0,None:None}[args.class_name])
