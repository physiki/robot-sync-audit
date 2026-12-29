"""Run variants of the auditor's video lag estimate on raw DROID to find why wrist and fixed cameras differ."""
import json, os, sys
import numpy as np, h5py
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import nnls
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gt_analyze as G, audit
F = 1000 / 15.0
data = sys.argv[1]
def smooth(x, fps=15.0):
    s = audit.SMOOTH_S * fps
    return gaussian_filter1d(x.astype(float), s) if s >= 0.5 else x
def nnls_lag(me, S, fps=15.0):
    """ME(t) ~ sum_j w_j |dS_j(t-L)| + b, w >= 0. R^2 per lag, and the peak."""
    dS = np.abs(np.diff(S, axis=0))
    rng = S.max(0) - S.min(0)
    cols = audit.moving_cols(np.diff(S, axis=0), rng, rel=0.05)
    if not cols: return None
    X = dS[:, cols] / (dS[:, cols].std(0) + 1e-12)
    X = np.stack([smooth(X[:, j]) for j in range(X.shape[1])], 1)
    y = smooth(me[1:])
    lags = audit.lag_range(fps, 0.5, 0.5, min_frames=5)
    n = len(y); r2 = np.full(len(lags), np.nan)
    for i, L in enumerate(lags):
        if L >= 0: a, b = X[:n - L], y[L:]
        else: a, b = X[-L:], y[:n + L]
        A = np.hstack([a, np.ones((len(a), 1))])
        A2 = np.hstack([A, -np.ones((len(a), 1))])  # intercept sign is free
        w, res = nnls(A2, b)
        pred = A2 @ w
        r2[i] = 1 - ((b - pred) ** 2).sum() / (((b - b.mean()) ** 2).sum() + 1e-12)
    p = audit.peak(lags, np.sqrt(np.clip(r2, 0, None)))
    return p
def joint_lead(S):
    """How many frames the wrist joints (4-6) lead the shoulder/elbow joints (0-3) in speed (positive = wrist leads)."""
    dS = np.abs(np.diff(S[:, :7], axis=0)); Z = dS / (dS.std(0) + 1e-12)
    a = smooth(np.sqrt((Z[:, :4] ** 2).sum(1))); b = smooth(np.sqrt((Z[:, 4:7] ** 2).sum(1)))
    lags = np.arange(-6, 7)
    p = audit.peak(lags, audit.xcorr_curve(b, a, lags))  # a(t) vs b(t-L): L > 0 means the shoulder lags = the wrist leads
    return p
rows = []
for d in sorted(os.listdir(data)):
    p = os.path.join(data, d)
    if not d.startswith("ep") or not os.path.isdir(p): continue
    meta = json.load(open(os.path.join(p, "meta.json")))
    f = h5py.File(os.path.join(p, "trajectory.h5")); T = f["observation/timestamp"]
    J = f["observation/robot_state/joint_positions"][:]; Gp = f["observation/robot_state/gripper_position"][:][:, None]
    C = f["observation/robot_state/cartesian_position"][:]
    S8 = np.hstack([J, Gp]); n = len(S8)
    jl = joint_lead(J) if n > 40 else None
    row = {"ep": d, "joint_lead_frames": jl["lag"] if jl else None, "cams": {}}
    for role in ("wrist", "ext1", "ext2"):
        serial = meta[f"{role}_cam_serial"]
        mp4 = os.path.join(p, f"{serial}.mp4")
        if not os.path.exists(mp4): continue
        ME, _, _ = G.me_from_mp4(mp4, n); m = min(len(ME), n)
        if m < 40: continue
        me = ME[:m]
        v = {}
        v["base"] = G.est(me, S8[:m])[0]
        Cu = C[:m].copy(); Cu[:, 3:] = np.unwrap(Cu[:, 3:], axis=0)
        v["cart"] = G.est(me, Cu)[0]
        v["cart_trans"] = G.est(me, Cu[:, :3])[0]
        v["shoulder"] = G.est(me, J[:m, :4])[0]
        v["wristj"] = G.est(me, J[:m, 4:7])[0]
        pn = nnls_lag(me, J[:m])
        v["nnls"] = {"status": "ok", "lag": pn["lag"], "corr": pn["corr"]} if pn and not pn["edge"] and pn["corr"] >= 0.3 else {"status": "undetermined"}
        row["cams"][role] = {k: {"status": x.get("status"), "lag_ms": (x["lag"] * F if x.get("status") == "ok" else None), "corr": x.get("corr")} for k, x in v.items()}
    f.close()
    rows.append(row)
    print(d, "jlead", None if jl is None else round(jl["lag"] * F, 1), " | ".join(f'{r}: ' + " ".join(f'{k}={x["lag_ms"]:.0f}' if x["lag_ms"] is not None else f'{k}=-' for k, x in c.items()) for r, c in row["cams"].items()), flush=True)
json.dump(rows, open(sys.argv[2], "w"), indent=1)
