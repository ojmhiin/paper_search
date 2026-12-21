"""Physics-consistent fault-cell injection for 98S pack discharge data.

Idea
----
In a series string every cell carries the same current, so pack voltage is
(apart from a small busbar/sensing offset) the sum of the 98 cell voltages.
An abnormal pack is therefore a normal pack in which one or a few cells follow
a different trajectory. We synthesise abnormal packs by replacing k cells of a
*real normal pack* with a fault-cell trajectory and re-summing:

    V_pack_new(t) = V_pack_base(t) + sum_j [ V_fault_j(t) - V_cell_j(t) ]

Fault-cell model (3 parameters, calibrated on the 5 real abnormal packs)
    U(x)      pseudo-OCV of the base pack's median cell, x = discharged Ah
              (U = V_med + R0 * I), extended past depletion by a reversal tail
              measured on real reversed cells.
    alpha     capacity ratio of the fault cell (alpha < 1 -> weak cell)
    delta     initial charge deficit [Ah] (large -> self-discharged / dead cell)
    dR        extra ohmic resistance [Ohm]
    V_fault(t) = U(delta + q(t)/alpha) - (R0 + dR) * I(t)

Fault types observed in the real data
    Type D ("dead / deep-self-discharged"): A1, A2, A4 - the cell is already at
           0.6-2.3 V at the start and reverses within ~2 min.
    Type W ("weak / low-capacity"): A3, A5 - the cell tracks the others, then
           diverges mid-discharge (median ~3.5 V) and reverses.
"""
import numpy as np

REV_FLOOR = -0.38  # observed reversal plateau of real abnormal cells [V]


def charge(d):
    t, I = d["t"], d["I"]
    return np.concatenate([[0.0], np.cumsum(I[1:] * np.diff(t)) / 3600.0])


def pack_R0(d, n=6):
    med = np.median(d["cells"], 1)
    return max((med[0] - med[n]) / max(d["I"][n], 1.0), 1e-4)


def median_pseudo_ocv(d):
    """Return (x grid [Ah], U(x)) for the median cell, monotone in x."""
    q = charge(d)
    med = np.median(d["cells"], 1).astype(float)
    U = med + pack_R0(d) * d["I"]
    m = d["I"] > 1.0
    x, U = q[m], U[m]
    U = np.minimum.accumulate(U)  # enforce monotone decrease (cell logging lag/noise)
    return x, U


def reversal_tail(D, keys=("abnormal__A3", "abnormal__A5")):
    """Tail template (pseudo-OCV vs extra Ah) from real reversed weak cells,
    starting where their pseudo-OCV crosses 2.6 V."""
    tails = []
    for k, d in D.items():
        if not k.startswith(keys):
            continue
        C = d["cells"]
        j = int(np.argmin(C.min(0)))
        q = charge(d)
        U = C[:, j] + pack_R0(d) * d["I"]
        i0 = int(np.argmax(U < 2.6))
        dq = q[i0:] - q[i0]
        u = np.minimum.accumulate(U[i0:])
        tails.append((dq, u))
    grid = np.linspace(0, 160, 1601)
    stack = [np.interp(grid, dq, u, right=u[-1]) for dq, u in tails]
    return grid, np.mean(stack, 0)


class FaultCellModel:
    def __init__(self, base, tail):
        self.base = base
        self.q = charge(base)
        self.I = base["I"]
        self.R0 = pack_R0(base)
        x, U = median_pseudo_ocv(base)
        tg, tu = tail
        # junction: where base pseudo-OCV reaches tail start (2.6 V)
        j = np.argmax(U < tu[0]) if (U < tu[0]).any() else len(U) - 1
        self.x = np.concatenate([x[:j], x[j] + tg])
        self.U = np.concatenate([U[:j], tu])
        self.U = np.maximum(self.U, REV_FLOOR + self.R0 * 80)  # pseudo-OCV floor

    def cell(self, alpha=1.0, delta=0.0, dR=0.0):
        xx = delta + self.q / alpha
        u = np.interp(xx, self.x, self.U, right=self.U[-1])
        v = u - (self.R0 + dR) * self.I
        return np.maximum(v, REV_FLOOR)


def inject(base, model, cells_idx, params):
    """Return a synthetic abnormal pack dict (copy of base) with faulty cells."""
    d = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in base.items()}
    C = d["cells"].astype(float)
    dV = np.zeros(len(C))
    for j, p in zip(cells_idx, params):
        vf = model.cell(**p)
        dV += vf - C[:, j]
        C[:, j] = vf
    d["cells"] = C.astype(np.float32)
    d["V"] = d["V"] + dV
    # the tester stops CC at 200 V: truncate the synthetic run at the first crossing
    cc = d["step"] == 1
    stop = np.where(cc & (d["V"] < 200.0))[0]
    if len(stop):
        n = stop[0] + 1
        for k in ("t", "V", "I", "Ah", "step", "cells", "temps"):
            d[k] = d[k][:n]
    return d


def fit_real_fault(d, j, tail, grid=None):
    """Grid-fit (alpha, delta, dR) of cell j of a real abnormal pack, using that
    pack's own median as base. Returns params and RMSE over the CC step."""
    m = FaultCellModel(d, tail)
    cc = d["step"] == 1
    target = d["cells"][:, j].astype(float)
    best = (np.inf, None)
    alphas = np.r_[np.linspace(0.3, 1.0, 36)]
    deltas = np.r_[np.linspace(0, 40, 81), np.linspace(45, 200, 32)]
    dRs = np.linspace(0, 0.004, 9)
    for a in alphas:
        for de in deltas:
            for r in dRs:
                e = np.sqrt(np.mean((m.cell(a, de, r)[cc] - target[cc]) ** 2))
                if e < best[0]:
                    best = (e, dict(alpha=float(a), delta=float(de), dR=float(r)))
    return best[1], best[0]


def junction_charge(model):
    """Discharged Ah at which the base median pseudo-OCV enters the steep knee (2.6 V)."""
    U = model.U
    return float(model.x[np.argmax(U < 2.6)]) if (U < 2.6).any() else float(model.x[-1])


def sample_params(rng, model, f=None):
    """Sample a fault cell by its *relative reversal onset* f = q_onset / Q_base.
    f < 0  : cell already depleted at start (dead / deep self-discharge, A1/A2/A4-like)
    0..0.6 : diverges in the mid-SOC plateau (A3/A5-like)
    > 0.6  : diverges only near end of discharge (looks like ordinary capacity mismatch)
    Calibration on the 5 real faults gave alpha ~0.98-1.0 and a charge deficit delta,
    i.e. self-discharging cells, so alpha is kept near 1."""
    Qj = junction_charge(model)
    Qtot = float(model.q[-1])
    if f is None:
        f = rng.uniform(-0.3, 0.95)
    alpha = rng.uniform(0.85, 1.0)
    delta = Qj - f * Qtot / alpha
    return dict(alpha=float(alpha), delta=float(delta), dR=float(rng.uniform(0, 0.002))), float(f)


def label_rule(cells, thr=0.5, vwin=3.5):
    """Abnormal if any cell deviates > thr from the pack median while the median
    cell is still >= vwin (plateau region). Reproduces the real labels on all
    sampled files; the original 'any 0.5 V deviation' rule does not (see notes)."""
    med = np.median(cells, 1)
    m = med >= vwin
    if not m.any():
        return 0, 0.0
    sev = float(np.abs(cells[m] - med[m, None]).max())
    return int(sev > thr), sev
