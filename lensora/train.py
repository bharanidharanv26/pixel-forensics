"""Train two complementary classifiers from scratch; export numeric arrays only."""
import argparse
from pathlib import Path

import numpy as np

from forensics import SIDE, features, predict, probability


def export(booster, prefix):
    nodes = []

    def visit(tree):
        i = len(nodes)
        nodes.append(None)
        if "leaf_value" in tree:
            nodes[i] = [-1,0,i,i,tree["leaf_value"]]
        else:
            assert tree["decision_type"] == "<="
            nodes[i] = [tree["split_feature"],tree["threshold"],visit(tree["left_child"]),
                        visit(tree["right_child"]),tree["internal_value"]]
        return i

    roots = [visit(row["tree_structure"]) for row in booster.dump_model()["tree_info"]]
    return {prefix+"_nodes":np.array(nodes),prefix+"_roots":np.array(roots)}


def train(rows, labels, prefix):
    import lightgbm as lgb
    model = lgb.LGBMClassifier(n_estimators=240,learning_rate=.055,num_leaves=24,max_depth=7,
                               min_child_samples=32,reg_lambda=2,subsample=.85,subsample_freq=1,
                               colsample_bytree=.72,class_weight="balanced",random_state=41,
                               n_jobs=3,verbosity=-1,force_col_wise=True,deterministic=True)
    model.fit(rows,labels)
    arrays = export(model.booster_,prefix)
    arrays["groups"] = features(np.zeros((SIDE,SIDE,3),np.uint8),layout=True)
    logits,_ = predict(arrays,prefix,rows[:100])
    np.testing.assert_allclose(logits,model.predict(rows[:100],raw_score=True),atol=1e-6)
    return arrays


def load(paths):
    batches = []
    for path in sorted(paths):
        with np.load(path, allow_pickle=False) as d:
            batches.append((d["keys"],d["x"],d["y"]))
    keys,x,y = map(np.concatenate,zip(*batches))
    if not np.isfinite(x).all() or set(y)!={0,1}:
        raise ValueError("Need finite image features and both classes")
    _,indices,counts = np.unique(keys,return_index=True,return_counts=True)
    # Drop entire repeated groups so a copy cannot enter another split.
    keep = indices[counts==1]
    return keys[keep],x[keep],y[keep]


def report(name, labels, predictions):
    from sklearn.metrics import balanced_accuracy_score, roc_auc_score
    print(name, "n =",len(labels), "balanced accuracy",round(balanced_accuracy_score(labels,predictions>=50),4),
          "AUC",round(roc_auc_score(labels,predictions),4))
    for value in (0,1):
        p = predictions[labels==value]
        print("  ",["Real","AI"][value], "photo / undecided / AI:",int(sum(p<=25)),
              int(sum((p>25)&(p<75))),int(sum(p>=75)))


def fit(paths,output):
    from sklearn.linear_model import LogisticRegression
    keys,x,y = load(paths)
    split = np.random.default_rng(41).permutation(len(y))%10
    train_mask = split>=2
    print("Fitting images (real / AI):",np.bincount(y[train_mask]),flush=True)
    if min(np.bincount(y[train_mask],minlength=2)) < 100:
        raise ValueError("Provide at least 100 distinct training images per class after splitting.")
    result = train(x[train_mask,:2].reshape(-1,x.shape[-1]),np.repeat(y[train_mask],2),"local")
    result.update(train(x[train_mask,2],y[train_mask],"whole"))
    # Calibrate the fusion only on separate originals, using equal class weights.
    def logits(mask):
        subset = x[mask]
        def run(prefix,i):
            return np.concatenate([predict(result,prefix,batch)[0]
                                   for batch in np.array_split(subset[:,i],1+len(subset)//64)])
        return np.column_stack((run("local",0),run("whole",2)))
    calibrate = LogisticRegression(class_weight="balanced").fit(logits(split==1),y[split==1])
    result["blend"] = np.r_[calibrate.coef_[0],calibrate.intercept_]
    if min(result["blend"][:2]) <= 0:
        raise ValueError("Validation failed: a classifier is negatively correlated with the labels")
    result["counts"] = np.stack([np.bincount(y[mask]) for mask in (train_mask,split==1,split==0)])
    print("Blend:",result["blend"],"Split counts:",result["counts"])
    report("Internal holdout",y[split==0],probability(calibrate.decision_function(logits(split==0))))
    np.savez_compressed(output,**result)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs",nargs="+",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    fit(args.inputs,args.output)
