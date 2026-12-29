"""Is the wrist-camera bias caused by motion energy saturation (the whole scene moves)? Low-resolution ME, speed transforms."""
import json, os, sys
import numpy as np, h5py, av
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gt_analyze as G, audit
F = 1000 / 15.0
data = sys.argv[1]
def me_multi(path, n, widths=(160, 40, 16)):
    c = av.open(path); s = c.streams.video[0]; s.codec_context.thread_type = "AUTO"
    cc = s.codec_context; out = {w: [] for w in widths}; prev = {}
    for fr in c.decode(s):
        for w in widths:
            h = max(2, int(round(cc.height * w / cc.width / 2)) * 2)
            g = fr.reformat(width=w, height=h, format="gray").to_ndarray().astype(np.int16)
            out[w].append(float(np.abs(g - prev[w]).mean()) if w in prev else np.nan); prev[w] = g
        if len(out[widths[0]]) >= n: break
    c.close(); return {w: np.array(v) for w, v in out.items()}
def est_spd(me, spd):
    r, _, _ = audit.video_lag_episode(me[1:], spd, 15.0); return r["lag"] * F if r["status"] == "ok" else None
res = {}
for d in sorted(os.listdir(data)):
    p = os.path.join(data, d)
    if not d.startswith("ep") or not os.path.isdir(p): continue
    meta = json.load(open(os.path.join(p, "meta.json")))
    with h5py.File(os.path.join(p, "trajectory.h5")) as f:
        S = np.hstack([f["observation/robot_state/joint_positions"][:], f["observation/robot_state/gripper_position"][:][:, None]])
    n = len(S)
    if n < 60: continue
    for role in ("wrist", "ext1", "ext2"):
        M = me_multi(os.path.join(p, meta[f"{role}_cam_serial"] + ".mp4"), n)
        m = min(len(M[160]), n); spd = audit.speed_norm(S[:m])
        if spd is None: continue
        r = res.setdefault("ext" if role != "wrist" else "wrist", {})
        for w in (160, 40, 16): r.setdefault(f"w{w}", []).append(est_spd(M[w][:m], spd))
        r.setdefault("spd^0.5", []).append(est_spd(M[160][:m], spd ** 0.5))
        r.setdefault("spd^2", []).append(est_spd(M[160][:m], spd ** 2))
        r.setdefault("log_me", []).append(est_spd(np.log1p(M[160][:m]), spd))
for role, r in res.items():
    for k, v in r.items():
        x = np.array([a for a in v if a is not None])
        print(role, k, f"n={len(x)} med {np.median(x):.1f} IQR {np.percentile(x,25):.1f}~{np.percentile(x,75):.1f}")
