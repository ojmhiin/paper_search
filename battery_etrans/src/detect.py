"""Pack-only detection of cell-level abnormality vs partial-discharge window length.

Train: synthetic packs (+ real normals) of training base packs.
Test : synthetic + real normals of held-out base packs (GroupKFold on base pack),
       and the 5 real abnormal packs (never trained on; scored by models whose
       synthetic data used the *other* abnormal pack's reversal tail).
"""
import os, sys, json
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

HERE = os.path.dirname(__file__)
Z = dict(np.load(os.path.join(HERE, "../../data/curves.npz"), allow_pickle=True))
G = Z["grid"]; V = Z["v"].astype(float); S = Z["s"].astype(float)
src, base, tail, y = Z["src"], Z["base"], Z["tail"], Z["y"].astype(int)
onset = Z["onset"]
real_n = (src == "real") & (y == 0)
real_a = (src == "real") & (y == 1)
syn = src == "syn"
VB = np.arange(2.9, 4.25, 0.01)  # reference curve bins (mean-cell pseudo-OCV)


def reference(idx):
    """Fleet reference slope g(v): median slope of normal packs per v bin."""
    vv, ss = V[idx].ravel(), S[idx].ravel()
    ok = np.isfinite(vv) & np.isfinite(ss)
    b = np.digitize(vv[ok], VB)
    g = np.array([np.median(ss[ok][b == i]) if (b == i).sum() > 20 else np.nan for i in range(len(VB) + 1)])
    # fill gaps
    fin = np.isfinite(g)
    g[~fin] = np.interp(np.flatnonzero(~fin), np.flatnonzero(fin), g[fin])
    return g


def feats(rows, W, g, kind="physics"):
    n = int(round(W / (G[1] - G[0])))
    v, s = V[rows, :n], S[rows, :n]
    pts = np.linspace(0, n - 1, 8).astype(int)
    raw = np.c_[Z["V0"][rows] / 98, Z["R0"][rows], v[:, pts], s[:, pts], v[:, 0] - v[:, -1]]
    if kind == "raw":
        return np.nan_to_num(raw, nan=0.0)
    r = s - g[np.clip(np.digitize(v, VB), 0, len(g) - 1)]
    med5 = np.stack([np.nanmedian(np.lib.stride_tricks.sliding_window_view(
        np.pad(s, ((0, 0), (4, 4)), mode="edge"), 9, axis=1)[:, :n], -1)], 0)[0]
    spike = s - med5
    # expected drop of mean-cell OCV over the window from the fleet curve, given start v
    phys = np.c_[np.nanmax(r, 1), np.nanmean(r, 1), np.nanstd(r, 1), np.nanargmax(np.nan_to_num(r, nan=-9), 1) / n,
                 r[:, -1], np.nanmax(spike, 1), np.nanmax(np.abs(np.diff(s, axis=1)), 1),
                 np.nanmin(r, 1)]
    # effective series count: k cells parked on the reversal plateau (c ~ -0.4 V incl. IR)
    # give v = a*u + (1-a)*c, s = a*g(u), a = (98-k)/98. Fit a on a grid.
    c = -0.4
    errs = []
    A = 1 - np.arange(0, 7) / 98.0
    for a in A:
        u = (v - (1 - a) * c) / a
        pred = a * g[np.clip(np.digitize(u, VB), 0, len(g) - 1)]
        errs.append(np.nanmean((s - pred) ** 2, 1))
    errs = np.stack(errs, 1)
    kbest = np.nanargmin(np.nan_to_num(errs, nan=9), 1)
    neff = np.c_[kbest, np.log(errs[:, 0] + 1e-12) - np.log(np.nanmin(errs, 1) + 1e-12), np.log(errs[:, 0] + 1e-12)]
    return np.nan_to_num(np.c_[raw, phys, neff], nan=0.0)


def run(W, kind="physics", n_splits=5, seed=0):
    groups = base
    usable = ~real_a
    idx = np.flatnonzero(usable)
    gkf = GroupKFold(n_splits=n_splits)
    score = np.full(len(y), np.nan)
    sa = {k: [] for k in np.flatnonzero(real_a)}
    for tr_g, te_g in gkf.split(idx, y[idx], groups[idx]):
        tr, te = idx[tr_g], idx[te_g]
        g = reference(tr[real_n[tr]])
        Xte = feats(te, W, g, kind)
        models = {}
        for excl in ("", "A3", "A5"):
            m_tr = tr if not excl else tr[tail[tr] != excl]
            clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, random_state=seed,
                                                 class_weight="balanced")
            clf.fit(feats(m_tr, W, g, kind), y[m_tr])
            models[excl] = clf
        score[te] = models[""].predict_proba(Xte)[:, 1]
        for k in sa:
            nm = str(base[k])
            excl = "A3" if "A3_" in nm else "A5" if "A5_" in nm else "A3"
            sa[k].append(models[excl].predict_proba(feats(np.array([k]), W, g, kind))[:, 1][0])
    for k in sa:
        score[k] = np.mean(sa[k])
    s_syn = syn
    auc_syn = roc_auc_score(y[s_syn], score[s_syn])
    # only positives whose onset is already inside the window (detectable in principle)
    pos_in = s_syn & (y == 1) & (onset <= W)
    m_in = s_syn & ((y == 0) | pos_in)
    auc_syn_in = roc_auc_score(y[m_in], score[m_in])
    rr = real_n | real_a
    auc_real = roc_auc_score(y[rr], score[rr])
    pct = {str(base[k]).split("__")[1][:2]: float((score[real_n] < score[k]).mean()) for k in sa}
    thr = np.min(score[real_a])
    fpr_all = float((score[real_n] >= thr).mean())
    return dict(W=W, kind=kind, auc_syn=auc_syn, auc_syn_onset_in_window=auc_syn_in,
                frac_pos_onset_in_window=float((onset[s_syn & (y == 1)] <= W).mean()),
                auc_real=auc_real, real_pct=pct, fpr_at_all5=fpr_all), score


def iso(W):
    """Unsupervised baseline: IsolationForest on real normals only (no augmentation)."""
    idx_n = np.flatnonzero(real_n)
    gkf = GroupKFold(5)
    sc = np.full(len(y), np.nan); sa = []
    for tr_g, te_g in gkf.split(idx_n, groups=base[idx_n]):
        tr, te = idx_n[tr_g], idx_n[te_g]
        g = reference(tr)
        f = IsolationForest(n_estimators=300, random_state=0).fit(feats(tr, W, g))
        sc[te] = -f.score_samples(feats(te, W, g))
        sa.append(-f.score_samples(feats(np.flatnonzero(real_a), W, g)))
    sc[real_a] = np.mean(sa, 0)
    rr = real_n | real_a
    return roc_auc_score(y[rr], sc[rr]), float((sc[real_n] >= sc[real_a].min()).mean())


if __name__ == "__main__":
    Ws = [float(w) for w in os.environ.get("WS", "5,10,20,40,60,80").split(",")]
    res = []
    for W in Ws:
        for kind in ("raw", "physics"):
            r, sc = run(W, kind)
            r["iso_auc_real"], r["iso_fpr_at_all5"] = iso(W) if kind == "physics" else (np.nan, np.nan)
            res.append(r)
            print(json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()}), flush=True)
            if kind == "physics":
                np.save(os.path.join(HERE, f"../results/score_W{int(W)}.npy"), sc)
    json.dump(res, open(os.path.join(HERE, "../results/detect_vs_window.json"), "w"), indent=1)
