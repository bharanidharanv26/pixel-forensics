"""Optional offline training workflow. Downloads public data only when explicitly run."""
import argparse
import subprocess
from pathlib import Path

from prepare import prepare
from train import fit
from evaluate import evaluate
from calibrate import calibrate


SOURCES = {
    "mixed": "julienlucas/midjourney-dalle-sd-nanobananapro-dataset/resolve/25c4fb41242b8b8e43dda7c5e6291ac74b34e16b",
    "pairs": "Parveshiiii/AI-vs-Real/resolve/bce7ac5b95c36c5013389341b94c75aa44882165",
    "nano": "SaunakSS/nano-banana-synthetic-images-1500/resolve/ad3a8487430c10d3c0d564ccea1642e85e8e3d58",
    "photos": "finedet/openimages/resolve/d492ad4d6c43af64c27bad62a1cdd6a39c6efaa7",
    "flux": "LucasFang/FLUX-Reason-6M/resolve/a92fe58364cbd2273dc10938184f995388052185",
}


def rebuild(root, workers):
    def download(source, remote, name=None):
        path = root / (name or Path(remote).name)
        if not path.exists():
            tmp = path.with_suffix(".part")
            url = f"https://huggingface.co/datasets/{SOURCES[source]}/{remote}"
            subprocess.run(["curl","-fL","--retry","2","-o",tmp,url],check=True)
            tmp.replace(path)
        return path

    root.mkdir(parents=True,exist_ok=True)
    features = root / "features"
    inputs = []

    def add(path, label=None):
        dest = features / (path.stem+".npz")
        if not dest.exists():
            prepare([path],features,workers,label)
        inputs.append((dest,path,label))

    for i in range(9):
        add(download("mixed",f"data/train-{i:05}-of-00009.parquet"))
    for i in range(2):
        add(download("pairs",f"data/train-{i:05}-of-00005.parquet",f"p{i}.parquet"))
    add(download("nano","nano-banana-synthetic-images-1500.zip","nano.zip"),1)
    add(download("photos","data/train-00000-of-00698.parquet","photos.parquet"),0)
    add(download("flux","Aesthetics-Part01/fluxdb-aesthetics-part01-00000-of-00415.parquet","flux.parquet"),1)
    candidate = root / "candidate.npz"
    feature_files = [item[0] for item in inputs]
    fit(feature_files,candidate)
    calibrate(inputs,candidate,workers)
    tests = [download("mixed",f"data/test-{i:05}-of-00002.parquet") for i in range(2)]
    evaluate(tests,feature_files,workers,candidate)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers",type=int,default=3)
    parser.add_argument("--data",type=Path,default=Path("training-data"))
    args = parser.parse_args()
    rebuild(args.data,args.workers)
