import sys, os, json, numpy as np, h5py
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gt_analyze as G, audit
from scipy.interpolate import CubicSpline
ep, role = sys.argv[1], sys.argv[2]
d = os.path.join(sys.argv[3] if len(sys.argv) > 3 else "data", ep)
meta = json.load(open(d + "/meta.json")); serial = meta[f"{role}_cam_serial"]
f = h5py.File(d + "/trajectory.h5"); T = f["observation/timestamp"]
J = f["observation/robot_state/joint_positions"][:]; Gp = f["observation/robot_state/gripper_position"][:][:, None]
S = np.hstack([J, Gp]); n = len(S)
rmid = (T["robot_state/read_start"][:] + T["robot_state/read_end"][:]) / 2.0
ec = T[f"cameras/{serial}_estimated_capture"][:].astype(float)
ME, BR, wh = G.me_from_mp4(f"{d}/{serial}.mp4", n); m = min(len(ME), n); me = ME[:m]
F = 1000 / 15
def show(name, SS):
    r, lags, c = G.est(me, SS[:m])
    print(f"{name:12s} lag {r.get('lag', float('nan'))*F:7.1f} ms corr {r.get('corr', 0):.3f} {r.get('status')} {r.get('reason','')}")
    print("   curve", " ".join(f"{L}:{v:.2f}" for L, v in zip(lags, c)) if c is not None else "")
show("raw", S)
t = np.arange(n, dtype=float)
for k in (0.25, 0.5, 0.81, 1.0, 2.0):
    cs = CubicSpline(t, S, axis=0); show(f"spline-{k}", cs(np.clip(t - k, 0, n - 1)))
    Sl = np.stack([np.interp(t - k, t, S[:, j]) for j in range(S.shape[1])], 1); show(f"linear-{k}", Sl)
Sal = np.stack([np.interp(ec, rmid, S[:, j]) for j in range(S.shape[1])], 1); show("time-ec", Sal)
print("(ec - rmid) per step ms:", np.percentile(ec - rmid, [5, 50, 95]))
