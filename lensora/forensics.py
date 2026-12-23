"""Pixel features shared by offline training and the local detector."""
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

SIDE = 128
WEIGHTS = Path(__file__).with_name("detector.npz")
GROUPS = ("Color", "Edges", "Fine detail", "Repeating patterns", "Grain")
WINDOW = cv2.createHanningWindow((SIDE, SIDE), cv2.CV_32F)
yy, xx = np.indices((SIDE, SIDE))
RINGS = (np.hypot(np.minimum(yy, SIDE-yy), np.minimum(xx, SIDE-xx)) // 6).astype(int)
AREAS = np.bincount(RINGS.ravel())


def features(rgb, layout=False):
    """No file format, resolution, filename, EXIF or source ID enters the model."""
    y, cr, cb = cv2.split(cv2.cvtColor(rgb.astype("f"), cv2.COLOR_RGB2YCrCb))
    result, groups = [], []

    def add(group, values):
        result.extend(values)
        if layout:
            groups.extend([group]*len(values))

    def stats(a):
        avg, sd = cv2.meanStdDev(a)
        return avg.item(), sd.item()

    def correlation(a, b):
        return cv2.mean(a*b)[0] / (cv2.mean(a*a)[0]*cv2.mean(b*b)[0]+1e-9)**.5

    add(0, (*stats(y), *stats(cr), *stats(cb), *stats(cv2.magnitude(cr, cb))))
    add(0, (np.mean(rgb == 0), np.mean(rgb == 255), np.mean(cv2.magnitude(cr,cb) < 2)))
    dx = cv2.Sobel(y, -1, 1, 0, scale=.125)
    dy = cv2.Sobel(y, -1, 0, 1, scale=.125)
    edge = cv2.magnitude(dx, dy)
    add(1, stats(edge))
    add(1, [np.mean(edge < n) for n in (.25, 1, 3, 8, 18, 40)])
    residuals = [cv2.Laplacian(a, -1) for a in (y, cr, cb)]
    noise, red, blue = residuals
    add(0, [correlation(noise, red), correlation(noise, blue), correlation(red, blue)])
    for plane in (y, cr, cb):
        previous = plane
        for scale in (.75, 1.5, 3, 6):
            smooth = cv2.GaussianBlur(plane, (0,0), scale)
            band = np.abs(previous-smooth)
            add(2, stats(band))
            previous = smooth
    for signal in (noise, red, blue):
        # Distribution of fine detail across small blocks, including quiet regions.
        blocks = cv2.resize(np.abs(signal), (12,12), interpolation=cv2.INTER_AREA).ravel()
        blocks.sort()
        add(4, blocks[[4, 16, 36, 72, 108, 128, 139]])
        add(4, stats(signal))
        clipped = np.tanh(signal*.35)
        for lag in (1,2,3,4,6,8,12,16):
            h = correlation(clipped[:,lag:], clipped[:,:-lag])
            v = correlation(clipped[lag:], clipped[:-lag])
            add(3, ((h+v)/2, abs(h-v)))
        # Repeating pixel phases survive in some generator outputs and resampled photos.
        for step in (2,4,8):
            phases = np.abs(clipped).reshape(SIDE//step,step,SIDE//step,step).mean((0,2))
            add(3, (phases.std()/(phases.mean()+1e-5), np.ptp(phases)))
    for signal in (y, (cr+cb), noise):
        spectrum = cv2.dft((signal-signal.mean())*WINDOW, flags=cv2.DFT_COMPLEX_OUTPUT)
        power = np.log1p(cv2.magnitude(spectrum[:,:,0],spectrum[:,:,1]))
        bands = np.bincount(RINGS.ravel(), weights=power.ravel()) / AREAS
        add(2, np.diff(bands))
        add(3, (power.max()-power.mean(), power.std()))
    edge_blocks = cv2.resize(edge, (12,12), interpolation=cv2.INTER_AREA).ravel()
    for residual in (noise, cv2.magnitude(red,blue)):
        values = cv2.resize(np.abs(residual), (12,12), interpolation=cv2.INTER_AREA).ravel()
        add(4, [correlation(values-values.mean(), edge_blocks-edge_blocks.mean())])
        for section in np.array_split(values[np.argsort(edge_blocks)],4):
            add(4, (section.mean(), section.std()))
    return np.asarray(groups if layout else result, dtype="i" if layout else "f")


def patch(rgb, x, y):
    h,w = rgb.shape[:2]
    left = max(0, min(w-SIDE, round(x*w)-SIDE//2))
    top = max(0, min(h-SIDE, round(y*h)-SIDE//2))
    return rgb[top:top+SIDE,left:left+SIDE]


def frame(rgb):
    return cv2.resize(rgb,(SIDE,SIDE),interpolation=cv2.INTER_AREA)


@lru_cache(maxsize=1)
def weights():
    with np.load(WEIGHTS,allow_pickle=False) as data:
        return dict(data)


def predict(model, prefix, rows):
    """Evaluate all trees at once and attribute each path change to a feature group."""
    nodes = model[prefix+"_nodes"]
    pointers = np.broadcast_to(model[prefix+"_roots"],(len(rows),len(model[prefix+"_roots"])))
    effects = np.zeros((len(rows),len(GROUPS)))
    indices = np.arange(len(rows))[:,None]
    for _ in range(16):
        f,threshold,left,right,value = nodes[pointers].transpose(2,0,1)
        if np.all(f < 0):
            return value.sum(1),effects
        feature = f.astype(int)
        new = np.where(rows[indices,feature] <= threshold,left,right).astype(int)
        change = nodes[new,4]-value
        np.add.at(effects,(indices,model["groups"][feature]),change)
        pointers = new
    raise ValueError("Invalid decision tree")


def probability(logit):
    return np.round(100/(1+np.exp(-np.clip(logit,-30,30))),2)


def views(rgb, model):
    coords = (.25,.5,.75) if min(rgb.shape[:2]) >= 384 else (.5,)
    rows = np.stack([features(patch(rgb,x,y)) for y in coords for x in coords])
    local, le = predict(model,"local",rows)
    whole, we = predict(model,"whole",features(frame(rgb))[None])
    return local,le,whole[0],we[0]


def scan(rgb):
    model = weights()
    local,le,whole,we = views(rgb,model)
    # Fuse evidence after averaging by image, never count crops as independent votes.
    a,b,c = model["blend"]
    score = a*local.mean()+b*whole+c
    effects = a*le.mean(0)+b*we
    measures = {name:round(float(value),4) for name,value in zip(GROUPS,effects)}
    return dict(scores={"Overall":float(probability(score)), "Fine detail":float(probability(local.mean())),
                        "Whole image":float(probability(whole))},
                tiles=probability(local).tolist() if len(local)==9 else [], factors=measures)
