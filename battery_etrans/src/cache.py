"""Parse raw CSVs once into compact npz (t, V, I, Ah, cells[Nx98], temps[Nx4], step)."""
import glob, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from loader import load_pack

def build(raw_root="../data/raw", out="../data/cache"):
    os.makedirs(out, exist_ok=True)
    for grp in ("normal", "abnormal"):
        for f in sorted(glob.glob(f"{raw_root}/{grp}/*.csv")):
            name = f"{grp}__{os.path.basename(f)[:-4]}"
            dst = f"{out}/{name}.npz"
            if os.path.exists(dst):
                continue
            df, cells, temps = load_pack(f)
            np.savez_compressed(dst, t=df.t.values, V=df.V.values, I=df.I.values, Ah=df.Ah.values,
                                step=df.step.values, cells=df[cells].values.astype(np.float32),
                                temps=df[temps].values.astype(np.float32))

def load_all(out="../data/cache"):
    return {os.path.basename(f)[:-4]: dict(np.load(f)) for f in sorted(glob.glob(f"{out}/*.npz"))}

if __name__ == "__main__":
    build()
