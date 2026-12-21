"""Pack-terminal-only features from a partial discharge window (no cell data)."""
import numpy as np

def pack_features(d, W=20.0, step=1.0):
    t, V, I = d["t"], d["V"].astype(float), d["I"].astype(float)
    q = np.concatenate([[0.0], np.cumsum(I[1:] * np.diff(t)) / 3600.0])
    m = (q <= W) & (d["step"] == 1)
    if q[m][-1] < W * 0.95:
        return None
    grid = np.arange(step, W + 1e-9, step)
    Vg = np.interp(grid, q[m][1:], V[m][1:])
    ocv = V[0]
    R = (V[0] - V[min(6, len(V) - 1)]) / max(I[min(6, len(V) - 1)], 1)
    slope = np.gradient(Vg, grid)
    # paper feature: max variation of 100 s voltage slope
    tt, vv = t[m], V[m]
    s100 = [np.polyfit(tt[(tt >= a) & (tt < a + 100)], vv[(tt >= a) & (tt < a + 100)], 1)[0]
            for a in np.arange(tt[1], tt[-1] - 100, 100)]
    dsl = np.abs(np.diff(s100)).max() if len(s100) > 2 else 0.0
    return np.r_[ocv, R, Vg[0], ocv - Vg[0], Vg - Vg[0], slope, dsl]
