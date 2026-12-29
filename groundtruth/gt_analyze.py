"""For each raw DROID episode: ground-truth time offset (h5) vs the auditor's estimate (MP4 motion energy x joint speed).

Positive = video lags state (the scene in the video is older than the state).
Ground truth = robot state time - camera capture time.
"""
import json, os, sys
import numpy as np, h5py
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import audit  # noqa: E402

FPS_NOMINAL = 15.0

def me_from_mp4(path, n_rows):
    import av
    c = av.open(path)
    s = c.streams.video[0]
    s.thread_type = "AUTO"
    cc = s.codec_context
    w = audit.ME_WIDTH
    h = max(2, int(round(cc.height * w / max(1, cc.width) / 2)) * 2)
    ME, BR, prev = [], [], None
    for fr in c.decode(s):
        g = fr.reformat(width=w, height=h, format="gray").to_ndarray().astype(np.int16)
        ME.append(float(np.abs(g - prev).mean()) if prev is not None else np.nan)
        BR.append(float(g.mean()))
        prev = g
        if len(ME) >= n_rows:
            break
    c.close()
    return np.array(ME), np.array(BR), (cc.width, cc.height)

def est(me, S, fps=FPS_NOMINAL):
    spd = audit.speed_norm(S)
    r, lags, c = audit.video_lag_episode(me[1:], spd, fps)
    return r, lags, c

def stats(x):
    x = np.asarray(x, float)
    return {"median": float(np.median(x)), "mean": float(x.mean()), "p5": float(np.percentile(x, 5)),
            "p95": float(np.percentile(x, 95)), "std": float(x.std())}

def interp_state(S, t_state, t_target):
    out = np.empty((len(t_target), S.shape[1]))
    for j in range(S.shape[1]):
        out[:, j] = np.interp(t_target, t_state, S[:, j])
    return out

def run(epdir):
    meta = json.load(open(os.path.join(epdir, "meta.json")))
    f = h5py.File(os.path.join(epdir, "trajectory.h5"), "r")
    T = f["observation/timestamp"]
    n = len(T["control/step_start"])
    rs = T["robot_state/read_start"][:].astype(float)
    re_ = T["robot_state/read_end"][:].astype(float)
    rmid = (rs + re_) / 2
    rts = T["robot_state/robot_timestamp_seconds"][:] * 1000.0 + T["robot_state/robot_timestamp_nanos"][:] / 1e6
    ss = T["control/step_start"][:].astype(float)
    J = f["observation/robot_state/joint_positions"][:]
    G = f["observation/robot_state/gripper_position"][:][:, None]
    S8 = np.hstack([J, G])
    skip = T["skip_action"][:].astype(bool)
    moving = f["observation/controller_info/movement_enabled"][:].astype(bool)
    dt = np.diff(ss)
    out = {"ep": os.path.basename(epdir), "uuid": meta["uuid"], "lab": meta["lab"], "success": meta["success"],
           "task": meta.get("current_task"), "n_steps": int(n), "step_ms": stats(dt),
           "robot_read_ms": stats(re_ - rs), "robot_ts_minus_read_start": stats(rts - rs),
           "skip_frac": float(skip.mean()), "cams": {}}
    roles = {meta.get("wrist_cam_serial"): "wrist", meta.get("ext1_cam_serial"): "ext1", meta.get("ext2_cam_serial"): "ext2"}
    for serial, role in roles.items():
        if serial is None:
            continue
        k = f"cameras/{serial}_estimated_capture"
        mp4 = os.path.join(epdir, f"{serial}.mp4")
        if k not in T or not os.path.exists(mp4):
            continue
        ec = T[k][:].astype(float)
        fr = T[f"cameras/{serial}_frame_received"][:].astype(float)
        crs = T[f"cameras/{serial}_read_start"][:].astype(float)
        lat = fr - ec
        co = {"role": role, "latency_const_ms": sorted(set(np.round(lat, 1).tolist()))[:3],
              "gt_ec_ms": stats(rmid - ec),            # relative to DROID's estimated capture time
              "gt_fr_ms": stats(rmid - fr),            # relative to the raw ZED image time
              "gt_ec_robotclock_ms": stats(rts - ec),
              "frame_age_at_read_ms": stats(crs - fr),
              "repeat_frames": int((np.diff(fr) == 0).sum()),
              "frame_interval_ms": stats(np.diff(fr))}
        ME, BR, wh = me_from_mp4(mp4, n)
        nf = len(ME)
        co["mp4_frames"] = nf
        co["mp4_wh"] = wh
        m = min(nf, n)
        if m < 30:
            co["est"] = {"status": "undetermined", "reason": f"only {m} frames"}
            out["cams"][role] = co
            continue
        me = ME[:m]
        # 1) auditor as is: row i = frame i, state i (same pairing as the LeRobot conversion), 7 joints + gripper
        r, lags, c = est(me, S8[:m])
        co["est"] = {k2: (float(v) if isinstance(v, (float, np.floating)) else v) for k2, v in r.items()}
        co["est_joints_only"] = {k2: (float(v) if isinstance(v, (float, np.floating)) else v)
                                 for k2, v in est(me, J[:m])[0].items()}
        # 2) re-align the state to the capture times using the ground truth, then run the auditor: should be near 0 if estimate and ground truth agree
        for name, tcap in (("resid_ec", ec[:m]), ("resid_fr", fr[:m])):
            S_al = interp_state(S8, rmid, tcap)
            rr = est(me, S_al)[0]
            co[name] = {k2: (float(v) if isinstance(v, (float, np.floating)) else v) for k2, v in rr.items()}
        # 3) only the 'moving' segments of the same episode
        out["cams"][role] = co
    f.close()
    return out

if __name__ == "__main__":
    root = sys.argv[1]
    res = []
    for d in sorted(os.listdir(root)):
        p = os.path.join(root, d)
        if not (os.path.isdir(p) and d.startswith("ep")):
            continue
        try:
            r = run(p)
        except Exception as e:
            r = {"ep": d, "error": repr(e)}
        res.append(r)
        cams = r.get("cams", {})
        print(d, r.get("lab"), r.get("n_steps"), " | ".join(
            f'{k}: gt_ec {v["gt_ec_ms"]["median"]:.0f} gt_fr {v["gt_fr_ms"]["median"]:.0f} est {v["est"].get("lag", float("nan")) * 1000 / FPS_NOMINAL if v["est"].get("status") == "ok" else v["est"].get("reason")} c={v["est"].get("corr", 0):.2f}'
            for k, v in cams.items()), r.get("error", ""), flush=True)
    json.dump(res, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
