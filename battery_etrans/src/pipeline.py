"""Large-scale synthetic generation -> compact pack-only curves + labels.

For every pack (real normal, real abnormal, synthetic) we keep only what a
pack-level BMS / tester would see, resampled on a charge grid of the CC step:
    v(q)  = (V_pack + R0*I) / 98     mean-cell pseudo-OCV          [V]
    s(q)  = -dV_pack/dq / 98         mean-cell differential slope  [V/Ah]
plus R0, V0 and the cell-level labels (computed from the hidden cell data):
    y         label_rule over the whole run (|cell-median|>0.5 V while median>=3.5 V)
    onset_q   discharged Ah at which that condition is first met (inf if never)

Output: ../data/curves.npz
"""
import os, sys, glob, json
import numpy as np
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(__file__))
from augment import FaultCellModel, reversal_tail, sample_params, inject, charge

CACHE = os.path.join(os.path.dirname(__file__), "../../data/cache")
DQ = 0.5
QMAX = 200.0
GRID = np.arange(DQ, QMAX + 1e-9, DQ)
N_PER_BASE = int(os.environ.get("NPB", 50))
P_BENIGN = 0.3


def load(key):
    return dict(np.load(f"{CACHE}/{key}.npz"))


def onset(cells, q, thr=0.5, vwin=3.5):
    med = np.median(cells, 1)
    hit = (med >= vwin) & (np.abs(cells - med[:, None]).max(1) > thr)
    return float(q[np.argmax(hit)]) if hit.any() else np.inf


def curves(d):
    """Pack-only curves on GRID (NaN past end of the CC step)."""
    cc = d["step"] == 1
    q = charge(d)[cc]
    V = d["V"][cc].astype(float)
    I = d["I"][cc].astype(float)
    n = min(6, len(V) - 1)
    R0 = (V[0] - V[n]) / max(I[n], 1.0)
    v = (V + R0 * I) / 98.0
    ok = GRID <= q[-1]
    vg = np.full(GRID.shape, np.nan)
    vg[ok] = np.interp(GRID[ok], q, v)
    # slope over a +-1 Ah centred window (robust to 0.1 V pack quantisation)
    sg = np.full(GRID.shape, np.nan)
    lo = np.interp(np.clip(GRID - 1.0, 0, None), q, v)
    hi = np.interp(np.minimum(GRID + 1.0, q[-1]), q, v)
    span = np.minimum(GRID + 1.0, q[-1]) - np.clip(GRID - 1.0, 0, None)
    sg[ok] = ((lo - hi) / span)[ok]
    return vg.astype(np.float32), sg.astype(np.float32), float(R0), float(V[0]), float(q[-1])


def label(d):
    q = charge(d)
    on = onset(d["cells"].astype(float), q)
    return int(np.isfinite(on)), on


def one_base(args):
    key, tails, seed = args
    rng = np.random.default_rng(seed)
    base = load(key)
    models = {tk: FaultCellModel(base, tl) for tk, tl in tails.items()}
    rows = []
    for i in range(N_PER_BASE):
        tk = rng.choice(list(tails))
        m = models[tk]
        benign = rng.random() < P_BENIGN
        k = int(rng.choice([1, 1, 1, 1, 1, 1, 1, 2, 2, 3, 4]))
        if benign:
            k = int(rng.integers(1, 6))
        idx = rng.choice(98, size=k, replace=False)
        ps, fs = [], []
        for _ in range(k):
            f = rng.uniform(0.9, 1.15) if benign else None
            p, f = sample_params(rng, m, f)
            ps.append(p); fs.append(f)
        d = inject(base, m, idx, ps)
        y, on = label(d)
        vg, sg, R0, V0, Qcc = curves(d)
        rows.append(dict(src="syn", base=key, tail=tk, benign=benign, k=k, fmin=min(fs),
                         y=y, onset=on, R0=R0, V0=V0, Qcc=Qcc, v=vg, s=sg))
    return rows


def real(key):
    d = load(key)
    y, on = label(d)
    vg, sg, R0, V0, Qcc = curves(d)
    return dict(src="real", base=key, tail="", benign=False, k=0, fmin=np.nan,
                y=y, onset=on, R0=R0, V0=V0, Qcc=Qcc, v=vg, s=sg)


def pack(rows):
    cols = [c for c in rows[0] if c not in ("v", "s")]
    out = {c: np.array([r[c] for r in rows]) for c in cols}
    out["v"] = np.stack([r["v"] for r in rows])
    out["s"] = np.stack([r["s"] for r in rows])
    out["grid"] = GRID
    return out


if __name__ == "__main__":
    keys = sorted(os.path.basename(f)[:-4] for f in glob.glob(f"{CACHE}/*.npz"))
    normals = [k for k in keys if k.startswith("normal__")]
    abn = [k for k in keys if k.startswith("abnormal__")]
    D = {k: load(k) for k in abn}
    tails = {"A3": reversal_tail(D, ("abnormal__A3",)), "A5": reversal_tail(D, ("abnormal__A5",))}
    with Pool(os.cpu_count()) as p:
        real_rows = p.map(real, normals + abn)
        syn = p.map(one_base, [(k, tails, 1000 + i) for i, k in enumerate(normals)], chunksize=4)
    rows = real_rows + [r for b in syn for r in b]
    out = pack(rows)
    np.savez_compressed(os.path.join(os.path.dirname(__file__), "../../data/curves.npz"), **out)
    y, src = out["y"], out["src"]
    print("real:", (src == "real").sum(), "abnormal", y[src == "real"].sum())
    s = src == "syn"
    print("synthetic:", s.sum(), "abnormal", y[s].sum(), "| benign-config", out["benign"][s].sum(),
          "abnormal among benign", y[s & out["benign"]].sum())
