"""Figures 1-2 with charge normalised by the normal-fleet median discharge (absolute capacity is confidential)."""
import os, sys, glob, numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
sys.path.insert(0, os.path.dirname(__file__))
from augment import charge, reversal_tail, FaultCellModel, fit_real_fault, sample_params, inject, label_rule
C = os.path.join(os.path.dirname(__file__), "../../data/cache")
L = lambda k: dict(np.load(f"{C}/{k}.npz"))
normals = sorted(os.path.basename(f)[:-4] for f in glob.glob(f"{C}/normal__*.npz"))
QN = np.median([charge(L(k))[-1] for k in normals])
abn = {k: L(k) for k in sorted(os.path.basename(f)[:-4] for f in glob.glob(f"{C}/abnormal__*.npz"))}
other = {"A3": ("abnormal__A5",), "A5": ("abnormal__A3",)}
fig, ax = plt.subplots(2, 5, figsize=(22, 7.5))
for i, (k, d) in enumerate(abn.items()):
    nm = k.split("__")[1][:2]
    tail = reversal_tail(abn, other.get(nm, ("abnormal__A3", "abnormal__A5")))
    x = charge(d) / QN; Cc = d["cells"].astype(float); j = int(np.argmin(Cc.min(0)))
    p, e = fit_real_fault(d, j, tail); m = FaultCellModel(d, tail)
    a = ax[0, i]; a.plot(x, Cc, color="0.85", lw=.4); a.plot(x, np.median(Cc, 1), "k", lw=1, label="median cell")
    a.plot(x, Cc[:, j], "r", label=f"real Cell{j+1}"); a.plot(x, m.cell(**p), "b--", label="model")
    a.set_title(f"{nm}: Cell{j+1}  RMSE(CC)={e*1000:.0f} mV"); a.set_xlabel("discharged charge / fleet median"); a.set_ylabel("Cell V"); a.legend(fontsize=7)
    T = d["temps"]; b = ax[1, i]
    for c in range(T.shape[1]): b.plot(x, T[:, c], label=f"T{[1,2,3,5][c]}")
    b.axvline(x[np.argmax(Cc[:, j] < 0)], color="r", ls=":", label="reversal"); b.set_xlabel("discharged charge / fleet median"); b.set_ylabel("Temp [°C]"); b.legend(fontsize=7)
fig.tight_layout(); fig.savefig("figs/fig1_abnormal_cells_fit_and_temp.png", dpi=110)

rng = np.random.default_rng(3); bk = normals[100]; base = L(bk)
tail = reversal_tail(abn, ("abnormal__A3", "abnormal__A5")); m = FaultCellModel(base, tail)
fig, ax = plt.subplots(1, 3, figsize=(18, 4.8))
xb = charge(base) / QN; ax[0].plot(xb, base["V"], "k", lw=2, label="real normal base")
for f in (0.35, 0.09, -0.24, 0.49, 0.73, 0.57, 0.56, 0.20):
    n = int(rng.integers(1, 4)); idx = rng.choice(98, n, replace=False)
    ps = [sample_params(rng, m, f)[0] for _ in range(n)]; d = inject(base, m, idx, ps); y, _ = label_rule(d["cells"])
    xx = charge(d) / QN; ax[0].plot(xx, d["V"], lw=1, label=f"syn f={f:+.2f} n={n} y={y}")
    ax[1].plot(xx, d["V"] - base["V"][:len(d["V"])])
ax[0].legend(fontsize=6); ax[0].set_title("Synthetic abnormal packs from one normal base"); ax[0].set_ylabel("Pack V")
ax[1].set_title("Injected pack-voltage deficit ΔV (syn − base)"); ax[1].set_ylabel("ΔV [V]")
for k in rng.choice(normals, 20, replace=False):
    d = L(k); ax[2].plot(charge(d) / QN, d["V"], color="0.7", lw=.8)
for d in abn.values(): ax[2].plot(charge(d) / QN, d["V"], "r", lw=1)
ax[2].set_title("Real packs (grey normal sample n=20, red abnormal n=5)")
for a in ax: a.set_xlabel("discharged charge / fleet median")
fig.tight_layout(); fig.savefig("figs/fig2_synthetic_examples.png", dpi=110)
