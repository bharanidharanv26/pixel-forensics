"""Refit the combination on the designated calibration split using production crops."""
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np

import forensics
from prepare import batches, fingerprint
from train import load


def init(weights, selected):
    global selection
    selection = selected
    cv2.setNumThreads(1)
    forensics.WEIGHTS = weights
    forensics.weights.cache_clear()


def measure(data):
    image = cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
    if image is None:
        return None
    rgb = cv2.cvtColor(image,cv2.COLOR_BGR2RGB)
    key = fingerprint(rgb)
    if key not in selection:
        return None
    local,_,whole,_ = forensics.views(rgb,forensics.weights())
    return key,local.mean(),whole


def calibrate(inputs, model, workers):
    from sklearn.linear_model import LogisticRegression
    keys,_,labels = load([f for f,_,_ in inputs])
    split = np.random.default_rng(41).permutation(len(labels))%10
    selected = dict(zip(keys[split==1],labels[split==1]))
    measured = {}
    with ProcessPoolExecutor(max_workers=workers,initializer=init,initargs=(model,set(selected))) as pool:
        for _,source,fixed in inputs:
            for batch in batches(source,fixed):
                for row in pool.map(measure,(data for data,_ in batch)):
                    if row is not None:
                        measured[row[0]] = row[1:]
    if set(measured) != set(selected):
        raise ValueError("Calibration images missing. Rebuild the feature cache.")
    x = np.asarray([measured[k] for k in selected])
    y = np.asarray(list(selected.values()))
    fit = LogisticRegression(class_weight="balanced").fit(x,y)
    with np.load(model,allow_pickle=False) as data:
        arrays = dict(data)
    blend = np.r_[fit.coef_[0],fit.intercept_]
    if min(blend[:2])<=0:
        raise ValueError("Invalid calibration; check sources.")
    print("Production crop fusion",len(y),blend,flush=True)
    arrays["blend"] = blend
    np.savez_compressed(model,**arrays)
