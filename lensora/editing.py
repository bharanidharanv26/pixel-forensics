"""Local photo corrections, landmark-aligned face repair and masked reconstruction."""
import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image

from download import ROOT

cv2.setNumThreads(3)


def infer(name, inputs):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    opts.enable_cpu_mem_arena = False
    session = ort.InferenceSession(str(ROOT / f"{name}.onnx"), opts, providers=["CPUExecutionProvider"])
    return session.run(None, inputs)[0][0].transpose(1, 2, 0)


def repair(image, mask):
    """Provide context around the brush stroke without downsampling the entire photo."""
    h, w = image.shape[:2]
    mask = cv2.resize(mask, (w, h), interpolation=cv2.INTER_NEAREST)
    x, y, mw, mh = cv2.boundingRect(mask)
    if not mw or np.count_nonzero(mask) > w * h * .45:
        raise ValueError("Brush a smaller area, covering up to 45% of the photo.")
    side = max(256, int(1.7 * max(mw, mh)))
    left = max(0, min(w - side, x + (mw - side)//2))
    top = max(0, min(h - side, y + (mh - side)//2))
    region = image[top:top+side, left:left+side]
    alpha = mask[top:top+side, left:left+side]
    size = (region.shape[1], region.shape[0])
    small = cv2.resize(region, (512, 512), interpolation=cv2.INTER_AREA)
    mark = cv2.resize(alpha, (512, 512), interpolation=cv2.INTER_AREA)
    mark = cv2.dilate(mark, np.ones((5, 5), np.uint8))
    result = infer("lama", {"image": small.transpose(2, 0, 1)[None].astype("f")/255,
                            "mask": (mark > 0)[None, None].astype("f")})
    patch = cv2.resize(result.clip(0, 255).astype("uint8"), size, interpolation=cv2.INTER_CUBIC)
    region[alpha > 0] = patch[alpha > 0]


def faces(image, strength):
    h, w = image.shape[:2]
    scale = min(1., 900 / max(h, w))
    thumb = cv2.resize(image, (max(1, round(w*scale)), max(1, round(h*scale))))
    detector = cv2.FaceDetectorYN.create(str(ROOT / "yunet.onnx"), "", thumb.shape[1::-1], .82)
    _, found = detector.detect(cv2.cvtColor(thumb, cv2.COLOR_RGB2BGR))
    if found is None:
        return 0
    # FFHQ five-point template used by GFPGAN, in the aligned 512px crop.
    template = np.array([[192.98,239.95],[318.9,240.19],[256.63,314.02],
                         [201.26,371.41],[313.09,371.15]], np.float32)
    count = 0
    for detection in sorted(found, key=lambda d: -d[2]*d[3])[:3]:
        if min(detection[2:4])/scale < 48:
            continue
        points = detection[4:14].reshape(5, 2) / scale
        transform, _ = cv2.estimateAffinePartial2D(points, template, method=cv2.LMEDS)
        if transform is None:
            continue
        crop = cv2.warpAffine(image, transform, (512, 512), borderMode=cv2.BORDER_REFLECT)
        output = infer("gfpgan", {"input": crop.transpose(2, 0, 1)[None].astype("f")/127.5 - 1})
        restored = ((output+1)*127.5).clip(0, 255).astype("uint8")
        mask = np.zeros((512, 512), np.float32)
        cv2.ellipse(mask, (256, 285), (154, 190), 0, 0, 360, strength, -1)
        mask = cv2.GaussianBlur(mask, (0, 0), 18)
        inv = cv2.invertAffineTransform(transform)
        # Limit blending to avoid allocating extra full-resolution float images.
        x, y, fw, fh = detection[:4] / scale
        x0, y0 = max(0, int(x-fw*.5)), max(0, int(y-fh*.5))
        target = image[y0:int(y+fh*1.5), x0:int(x+fw*1.5)]
        inv[:, 2] -= (x0, y0)
        size = target.shape[1::-1]
        alpha = cv2.warpAffine(mask, inv, size)
        patch = cv2.warpAffine(restored, inv, size)
        target[:] = cv2.blendLinear(patch, target, alpha, 1-alpha)
        count += 1
    return count


def adjust(rgb, mode, detail, lighting, color):
    ycc = cv2.cvtColor(rgb, cv2.COLOR_RGB2YCrCb)
    luma = ycc[:, :, 0].copy()
    if lighting:
        # A smooth curve lifts deep shadows and rolls off bright highlights.
        v = np.arange(256)/255
        curve = 255*(v + lighting*(.34-v)*v*(1-v)*.96)
        luma = cv2.LUT(luma, np.rint(curve).clip(0, 255).astype("uint8"))
    if mode == "restore":
        if detail:
            smooth = cv2.bilateralFilter(luma, 5, 18, 3)
            blur = cv2.GaussianBlur(smooth, (0, 0), 1.6)
            sharp = cv2.addWeighted(smooth, 1.85, blur, -.85, 0)
            luma = cv2.addWeighted(luma, 1-detail, sharp, detail, 0)
        if color:
            for channel in (1, 2):
                plane = ycc[:, :, channel]
                bias = np.clip(128-plane.mean(), -16, 16)
                plane[:] = cv2.addWeighted(plane, 1, plane, 0, bias*color)
    else:
        if detail:
            base = cv2.GaussianBlur(luma, (0, 0), 2.1)
            luma = cv2.addWeighted(luma, 1+.42*detail, base, -.42*detail, 0)
            rng = np.random.default_rng(20)
            for i in range(0, len(luma), 512):
                band = luma[i:i+512]
                noise = rng.standard_normal(band.shape, dtype=np.float32)
                band[:] = np.rint(band + noise*(detail*3.7)).clip(0, 255)
        if color:
            v = np.arange(256)-128
            curve = 128 + v*(1-.42*color*np.minimum(1, np.abs(v)/76))
            for channel in (1, 2):
                ycc[:, :, channel] = cv2.LUT(ycc[:, :, channel], curve.round().astype("uint8"))
    ycc[:, :, 0] = luma
    return cv2.cvtColor(ycc, cv2.COLOR_YCrCb2RGB)


def edit(photo, mode, detail, lighting, color, face, mask=None):
    rgb = np.array(photo.convert("RGB"))
    if mask is not None:
        repair(rgb, mask)
    if detail or lighting or color:
        rgb = adjust(rgb, mode, detail/100, lighting/100, color/100)
    count = faces(rgb, face/100) if face else 0
    result = Image.fromarray(rgb)
    if "A" in photo.getbands():
        result.putalpha(photo.getchannel("A"))
    return result, count
