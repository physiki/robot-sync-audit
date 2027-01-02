#!/usr/bin/env python3
"""Camera lag in one UnifoLM-WBT-Dataset V3.0 task (Unitree G1, whole-body teleoperation).

The recorded configuration (root pose + 29 joints) and a G1 model give the 6-axis motion of the link
each camera is mounted on. The lag is the delay at which that motion best explains the optical flow.
Positive = the image is later than the robot state in the same row.

Usage: python lag.py G1_WBT_SMPL_Dex1_Pick_Up_Bread --out results/first [--part last]
Needs: git clone https://github.com/google-deepmind/mujoco_menagerie (pass --model if it is elsewhere)
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

import av
import cv2
import mujoco
import numpy as np
import pandas as pd
from huggingface_hub import hf_hub_download
from scipy.ndimage import gaussian_filter1d

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import audit  # noqa: E402  (cross-correlation helpers shared with the main audit)

cv2.setNumThreads(1)
FPS = 30
SIGMA = audit.SMOOTH_S * FPS      # same smoothing on both signals
MAX_LAG = 15                      # frames, searched in both directions
MAX_EPISODES, MAX_FRAMES = 8, 1000
MIN_FIT = 0.2                     # below this share of explained flow the lag is undetermined
STATE = "observation.state.robot_q_current"
CAMERAS = {"head_stereo_left": "torso_link", "head_stereo_right": "torso_link",
           "wrist_left": "left_wrist_yaw_link", "wrist_right": "right_wrist_yaw_link"}
WRIST_JOINTS = [19, 20, 21, 26, 27, 28]


def link_motion(model, Q):
    """Frame-to-frame rotation and translation of each camera link, in its own frame: {link: (n, 6)}."""
    data = mujoco.MjData(model)
    ids = {b: model.body(b).id for b in set(CAMERAS.values())}
    R, P = {b: [] for b in ids}, {b: [] for b in ids}
    for q in Q:
        data.qpos[:] = q
        mujoco.mj_kinematics(model, data)
        for b, i in ids.items():
            R[b].append(data.xmat[i].reshape(3, 3).copy())
            P[b].append(data.xpos[i].copy())
    out = {}
    for b in ids:
        r, p = np.array(R[b]), np.array(P[b])
        D = np.einsum("nji,njk->nik", r[:-1], r[1:])
        T = np.full((len(Q), 6), np.nan)
        T[1:, 0] = (D[:, 2, 1] - D[:, 1, 2]) / 2
        T[1:, 1] = (D[:, 0, 2] - D[:, 2, 0]) / 2
        T[1:, 2] = (D[:, 1, 0] - D[:, 0, 1]) / 2
        T[1:, 3:] = np.einsum("nji,nj->ni", r[:-1], p[1:] - p[:-1])
        out[b] = T
    return out


def image_motion(frames):
    """Mean optical flow in a 4x3 grid, (n, 24), from 160x120 grey frames."""
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_ULTRAFAST)
    F = np.full((len(frames), 24), np.nan)
    for i in range(1, len(frames)):
        f = dis.calc(frames[i - 1], frames[i], None)
        F[i] = f.reshape(3, 40, 4, 40, 2).mean(axis=(1, 3)).reshape(-1)
    return F


def flow_lag(F, T):
    """Regress flow[t] on link motion[t - L] for every L; the best L (sub-frame) is the lag."""
    F, T = gaussian_filter1d(F[1:], SIGMA, axis=0), gaussian_filter1d(T[1:], SIGMA, axis=0)
    n = len(F)
    if n < 120:
        return {"status": "undetermined", "reason": "too short"}
    lags, fit = np.arange(-MAX_LAG, MAX_LAG + 1), []
    y = F[MAX_LAG:n - MAX_LAG]
    y = y - y.mean(0)
    for L in lags:
        x = T[MAX_LAG - L:n - MAX_LAG - L]
        x = np.c_[x / (x.std(0) + 1e-12), np.ones(len(x))]
        b, *_ = np.linalg.lstsq(x, y, rcond=None)
        fit.append(1 - ((y - x @ b) ** 2).sum() / (y ** 2).sum())
    p = audit.peak(lags, np.array(fit))
    ok = not p["edge"] and p["corr"] >= MIN_FIT
    return {"status": "ok" if ok else "undetermined", "lag": p["lag"], "corr": p["corr"]}


def read_frames(path, t0, t1):
    c = av.open(path)
    s = c.streams.video[0]
    s.codec_context.thread_count, s.codec_context.thread_type = 2, "AUTO"
    tb, T, G = float(s.time_base), [], []
    if t0 > 1:
        c.seek(int((t0 - 0.5) / tb), stream=s, backward=True, any_frame=False)
    for fr in c.decode(s):
        t = fr.pts * tb
        if t > t1 + 0.02:
            break
        if t >= t0 - 0.02:
            T.append(t)
            G.append(np.ascontiguousarray(fr.reformat(160, 120, "gray").to_ndarray()))
    c.close()
    return np.array(T), G


def pick_episodes(em, part):
    """Per camera, up to 8 episodes from the first (or last) video file, plus neighbours if it holds fewer than 4."""
    plan = {}
    for cam in CAMERAS:
        k = f"videos/observation.images.{cam}"
        z = em[[k + "/chunk_index", k + "/file_index"]].apply(tuple, axis=1)
        files = sorted(set(z), reverse=part == "last")
        use = files[:1]
        while z.isin(use).sum() < 4 and len(use) < min(3, len(files)):
            use = files[:len(use) + 1]
        rows = em[z.isin(use)]
        plan[cam] = rows.head(MAX_EPISODES) if part == "first" else rows.tail(MAX_EPISODES)
    return plan


def summary(results):
    ok = [r for r in results if r.get("status") == "ok"]
    out = {"n": len(results), "n_ok": len(ok)}
    if len(ok) >= 3:
        ms = np.array([r["lag"] for r in ok]) * 1000 / FPS
        out.update(ms=round(float(np.median(ms)), 1), q25=round(float(np.percentile(ms, 25)), 1),
                   q75=round(float(np.percentile(ms, 75)), 1))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("task")
    ap.add_argument("--out", default=os.path.join(HERE, "results", "first"))
    ap.add_argument("--part", choices=["first", "last"], default="first")
    ap.add_argument("--model", default=os.path.join(HERE, "mujoco_menagerie", "unitree_g1", "g1.xml"))
    a = ap.parse_args()
    start, repo, cache = time.time(), "unitreerobotics/" + a.task, tempfile.mkdtemp(prefix="wbt_")
    model = mujoco.MjModel.from_xml_path(a.model)
    os.makedirs(a.out, exist_ok=True)

    def get(p):
        return hf_hub_download(repo, p, repo_type="dataset", cache_dir=cache)

    try:
        em = pd.read_parquet(get("meta/episodes/chunk-000/file-000.parquet"))
        plan = pick_episodes(em, a.part)
        vids = sorted({(c, int(r[f"videos/observation.images.{c}/chunk_index"]),
                        int(r[f"videos/observation.images.{c}/file_index"])) for c in CAMERAS for _, r in plan[c].iterrows()})
        want = {int(e) for c in CAMERAS for e in plan[c]["episode_index"]}
        rows = em[em["episode_index"].isin(want)]
        files = sorted({(int(r["data/chunk_index"]), int(r["data/file_index"])) for _, r in rows.iterrows()})
        names = [f"videos/observation.images.{c}/chunk-{x:03d}/file-{y:03d}.mp4" for c, x, y in vids]
        names += [f"data/chunk-{x:03d}/file-{y:03d}.parquet" for x, y in files]
        with ThreadPoolExecutor(4) as ex:
            paths = list(ex.map(get, names))
        vpath = dict(zip(vids, paths))
        df = pd.concat([pd.read_parquet(p) for p in paths[len(vids):]])
        eps = {}
        for e, g in df.groupby("episode_index"):
            g = g.sort_values("frame_index")
            eps[int(e)] = {"q": np.stack(g[STATE]).astype(float), "ts": g["timestamp"].to_numpy(float),
                           "cmd": np.stack(g["action.robot_wrist_ref"]).astype(float)}
        motion = {}

        def measure(cam):
            k, out = f"videos/observation.images.{cam}", []
            for _, r in plan[cam].iterrows():
                e = int(r["episode_index"])
                if e not in eps:
                    continue
                n = len(eps[e]["q"])
                w = min(n, MAX_FRAMES)
                o = (n - w) // 2
                t0 = float(r[k + "/from_timestamp"]) + o / FPS
                T, G = read_frames(vpath[cam, int(r[k + "/chunk_index"]), int(r[k + "/file_index"])], t0, t0 + (w - 1) / FPS)
                if len(G) != w or np.abs(T - t0 - np.arange(w) / FPS).max() > 0.01:
                    out.append((e, None, o, w))
                else:
                    out.append((e, image_motion(G), o, w))
            return out

        with ThreadPoolExecutor(2) as ex:
            flows = dict(zip(CAMERAS, ex.map(measure, CAMERAS)))
        res = {"task": a.task, "part": a.part, "total_episodes": len(em),
               "timestamp_is_frame_index_over_fps": bool(all(np.abs(e["ts"] - np.arange(len(e["ts"])) / FPS).max() < 5e-4
                                                             for e in eps.values())), "cameras": {}}
        for cam, items in flows.items():
            lags = []
            for e, F, o, w in items:
                if F is None:
                    continue
                if e not in motion:
                    motion[e] = link_motion(model, eps[e]["q"])
                lags.append({"episode": e, **flow_lag(F, motion[e][CAMERAS[cam]][o:o + w])})
            res["cameras"][cam] = {**summary(lags), "episodes": [
                {"episode": x["episode"], "status": x["status"], "lag_ms": round(x["lag"] * 1000 / FPS, 1) if "lag" in x else None,
                 "fit": round(x["corr"], 2) if "corr" in x else None} for x in lags]}
        left = {e: F for e, F, _, _ in flows["head_stereo_left"] if F is not None}
        right = {e: F for e, F, _, _ in flows["head_stereo_right"] if F is not None}
        near, stereo = np.arange(-6, 7), []
        for e in sorted(set(left) & set(right)):
            c = np.nanmean([audit.xcorr_curve(left[e][1:, j], right[e][1:, j], near) for j in range(24)], axis=0)
            p = audit.peak(near, c)
            stereo.append({"status": "undetermined" if p["edge"] else "ok", **p})
        res["head_right_minus_left"] = summary(stereo)
        res["wrist_command_to_state"] = summary(
            [audit.cmd_lag_episode(e["cmd"], e["q"][:, 7:][:, WRIST_JOINTS], FPS)[0] for e in eps.values()])
        res["seconds"] = round(time.time() - start)
        with open(os.path.join(a.out, a.task + ".json"), "w") as f:
            json.dump(res, f, indent=1)
        print(json.dumps({k: v for k, v in res.items() if k != "cameras"}),
              {c: v.get("ms") for c, v in res["cameras"].items()})
    finally:
        shutil.rmtree(cache, ignore_errors=True)


if __name__ == "__main__":
    main()
