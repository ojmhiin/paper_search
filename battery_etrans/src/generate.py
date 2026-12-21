"""Generate synthetic abnormal (and hard-negative) packs from real normal packs."""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from cache import load_all
from augment import FaultCellModel, reversal_tail, sample_params, inject, label_rule


def generate(D, tail_keys, n_per_base=60, seed=0, bases=None):
    rng = np.random.default_rng(seed)
    tail = reversal_tail(D, tail_keys)
    bases = bases or [k for k in D if k.startswith("normal__")]
    out = []
    for b in bases:
        model = FaultCellModel(D[b], tail)
        for i in range(n_per_base):
            k = rng.choice([1, 1, 1, 1, 1, 1, 1, 2, 2, 3, 4][:])
            idx = rng.choice(98, size=k, replace=False)
            ps, fs = zip(*[sample_params(rng, model) for _ in range(k)])
            d = inject(D[b], model, idx, ps)
            y, sev = label_rule(d["cells"])
            out.append(dict(base=b, cells_idx=idx.tolist(), params=list(ps), f=list(fs), y=y, severity=sev, data=d))
    return out


if __name__ == "__main__":
    D = load_all()
    syn = generate(D, ("abnormal__A3", "abnormal__A5"), n_per_base=60)
    ys = np.array([s["y"] for s in syn])
    print(len(syn), "synthetic packs;", ys.sum(), "abnormal by rule;", (1 - ys).sum(), "hard negatives")
    os.makedirs("../data/synthetic", exist_ok=True)
    meta = [{k: v for k, v in s.items() if k != "data"} for s in syn]
    json.dump(meta, open("../data/synthetic/meta.json", "w"), indent=0)
    for i, s in enumerate(syn):
        d = s["data"]
        np.savez_compressed(f"../data/synthetic/syn_{i:05d}.npz", **{k: d[k] for k in ("t", "V", "I", "step", "cells", "temps")})
