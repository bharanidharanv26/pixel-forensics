"""Install only the expected checkpoints. No model hub access during inference."""
import hashlib
from pathlib import Path
import subprocess

ROOT = Path(__file__).parent / "models"
HF = "https://huggingface.co/"
files = {
    "smaug.onnx": (HF + "21amd21/smaug-ai-image-detector-web/resolve/main/model.onnx", "982222b91a85102fc7fadfce488c182afd9556f7166343f51606670724b951e6"),
    "detectra.onnx": (HF + "s-gehring/detectra-openfake/resolve/main/model.onnx", "b5bd0fd699469b721b00f6a5626a2616b2b0a34283eece124d90451147ab7fc6"),
    "gfpgan.onnx": (HF + "facefusion/models-3.0.0/resolve/main/gfpgan_1.4.onnx", "accc4757b26bdb89b32b4d3500d4f79c9dff97c1dd7c7104bf9dcb95e3311385"),
    "yunet.onnx": ("https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx", "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
    "lama.onnx": (HF + "Carve/LaMa-ONNX/resolve/main/lama_fp32.onnx", "1faef5301d78db7dda502fe59966957ec4b79dd64e16f03ed96913c7a4eb68d6"),
}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


if __name__ == "__main__":
    for name, (url, sha) in files.items():
        path = ROOT / name
        if path.exists() and digest(path) == sha:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        subprocess.run(["curl", "-fL", "--retry", "2", "-o", tmp, url], check=True)
        if digest(tmp) != sha:
            raise RuntimeError(f"Invalid checkpoint for {name}. Check the model revision.")
        tmp.replace(path)
