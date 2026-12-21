"""Per-pack summary over all cached packs: label-rule severity, first/initial stats,
reversed cells, temperature spread, capacity. Writes results/pack_summary.csv."""
import glob, os, sys
import numpy as np, pandas as pd
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(__file__))
from augment import label_rule

CACHE = os.path.join(os.path.dirname(__file__), "../../data/cache")

def summarize(f):
    d = np.load(f); c = d["cells"].astype(float); I = d["I"]; t = d["t"]; T = d["temps"].astype(float)
    name = os.path.basename(f)[:-4]; grp, pid = name.split("__", 1)
    med = np.median(c, 1)
    y, sev = label_rule(c)
    dev0 = np.abs(c[0] - med[0])
    dt = np.diff(t, prepend=t[0]); q = np.cumsum(np.abs(I) * dt) / 3600
    m = med >= 3.5
    worst = int(np.argmax(np.abs(c[m] - med[m, None]).max(0))) + 1 if m.any() else -1
    for thr in (0.3, 0.2):
        pass
    Tv = T[:, np.all(np.isfinite(T), 0)] if T.size else T
    return dict(group=grp, pack=pid, deg55=pid.endswith("55deg"), n=len(t), dur_h=(t[-1]-t[0])/3600,
                Q_Ah=q[-1], V0=d["V"][0], cell_med0=med[0], cell_min0=c[0].min(), dev0_max=dev0.max(),
                sev_plateau=sev, label=y, worst_cell=worst,
                n_rev=int((c.min(0) < 0).sum()), min_cell=c.min(),
                n_dev03=int((np.abs(c[m]-med[m,None]).max(0) > 0.3).sum()) if m.any() else 0,
                T0=np.nanmean(T[0]) if T.size else np.nan,
                dT_max=np.nanmax(T - T[0]) if T.size else np.nan,
                Tspread_max=np.nanmax(np.nanmax(T,1)-np.nanmin(T,1)) if T.size else np.nan)

if __name__ == "__main__":
    fs = sorted(glob.glob(f"{CACHE}/*.npz"))
    with Pool(os.cpu_count()) as p: rows = p.map(summarize, fs)
    df = pd.DataFrame(rows)
    os.makedirs("results", exist_ok=True); df.to_csv("results/pack_summary.csv", index=False)
    print(df.groupby("group").agg(n=("pack","size"), abnormal=("label","sum")))
    print(df.groupby("group").sev_plateau.describe(percentiles=[.5,.9,.99]).round(3))
    print(df[(df.group=="normal")].sort_values("sev_plateau", ascending=False).head(12)[
        ["pack","sev_plateau","worst_cell","n_dev03","cell_med0","dev0_max","n_rev","Q_Ah","dT_max"]].round(3).to_string())
    print(df[df.group=="abnormal"][["pack","sev_plateau","worst_cell","cell_med0","Q_Ah","n_rev"]].round(3).to_string())
