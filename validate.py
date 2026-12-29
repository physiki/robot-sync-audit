#!/usr/bin/env python3
"""Estimator validation: inject known delays (integer and fractional frames) into real datasets and check they are recovered.

Usage: python validate.py <repo_id> [<repo_id> ...] --out report/validation.json

- command -> state: delay the state by k frames, S'(t) = S(t-k); the estimated lag should grow by k.
- video -> state: delay the per-row motion energy by k frames, ME'(t) = ME(t-k); the estimated offset should grow by k.
Error = (estimate(k) - estimate(0)) - k, per episode. Fractional shifts use a cubic spline.
"""
import argparse
import json
import math
import os
import shutil
import sys
import time

import numpy as np
from scipy.interpolate import CubicSpline

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit  # noqa: E402

SHIFTS = [-5, -3, -1, -0.5, 0.5, 1, 1.5, 2.5, 3, 5]


def shift(x, k):
    """x(t-k) at integer t. Edges are cut off later."""
    n = len(x)
    t = np.arange(n, dtype=float)
    if float(k).is_integer():
        k = int(k)
        y = np.empty_like(x)
        if k > 0:
            y[k:] = x[:n - k]
            y[:k] = x[0]
        elif k < 0:
            y[:n + k] = x[-k:]
            y[n + k:] = x[-1]
        else:
            y = x.copy()
        return y
    cs = CubicSpline(t, x, axis=0)
    return cs(np.clip(t - k, 0, n - 1))


def run(repo, cache_root):
    fx = audit.Fetcher(repo, os.path.join(cache_root, "val__" + repo.replace("/", "__")))
    res, timing = {}, {}
    try:
        plan = audit.load_plan(repo, fx, res, timing)
    finally:
        shutil.rmtree(fx.cache, ignore_errors=True)
    fps = plan["fps"]
    eps = plan["episodes"]
    an, sn = plan["an"], plan["sn"]
    adim, sdim = eps[0]["A"].shape[1], eps[0]["S"].shape[1]
    ai, si, how = audit.match_joints(an, sn, adim, sdim)
    out = {"repo_id": repo, "fps": fps, "robot_type": res["meta"].get("robot_type"),
           "version": plan["version"], "episodes": len(eps)}
    M = int(math.ceil(max(abs(s) for s in SHIFTS))) + 2

    # ---- command -> state
    if ai is not None:
        keep = audit.drop_gripper(sn, si) if sn else si
        sel = [k for k, s in enumerate(si) if s in keep] if sn else list(range(len(si)))
        ai2, si2 = [ai[k] for k in sel], [si[k] for k in sel]
        errs = {k: [] for k in SHIFTS}
        base_l = []
        for e in eps:
            A, S = e["A"][:, ai2], e["S"][:, si2]
            b, _, _ = audit.cmd_lag_episode(A[M:-M], S[M:-M], fps)
            if b["status"] != "ok":
                continue
            base_l.append(b["lag"])
            for k in SHIFTS:
                r, _, _ = audit.cmd_lag_episode(A[M:-M], shift(S, k)[M:-M], fps)
                errs[k].append((r["lag"] - b["lag"] - k) if r["status"] == "ok" else None)
        out["cmd_state"] = summarize(errs, base_l, fps)
    else:
        out["cmd_state"] = {"status": "undetermined", "reason": how}

    # ---- video -> state
    out["video"] = {}
    for cam in plan["cam_out"]:
        errs = {k: [] for k in SHIFTS}
        base_l = []
        for e in eps:
            me = e["me"].get(cam)
            if me is None:
                continue
            spd = audit.speed_norm(e["S"])
            if spd is None:
                continue
            m = me[1:]
            if not np.isfinite(m).all():
                m = np.where(np.isfinite(m), m, np.nanmedian(m))
            b, _, _ = audit.video_lag_episode(m[M:-M], spd[M:-M], fps)
            if b["status"] != "ok":
                continue
            base_l.append(b["lag"])
            for k in SHIFTS:
                r, _, _ = audit.video_lag_episode(shift(m, k)[M:-M], spd[M:-M], fps)
                errs[k].append((r["lag"] - b["lag"] - k) if r["status"] == "ok" else None)
        out["video"][cam] = summarize(errs, base_l, fps)
        out["video"][cam]["kind"] = plan["cam_meta"][cam]["kind"]
    return out


def summarize(errs, base_l, fps):
    o = {"episodes_used": len(base_l), "baseline_lag_frames_median": audit.jnum(np.median(base_l), 3) if base_l else None,
         "by_shift": {}}
    allabs, int_abs, frac_abs, fails = [], [], [], 0
    for k, v in errs.items():
        good = [x for x in v if x is not None]
        fails += len(v) - len(good)
        if not good:
            o["by_shift"][str(k)] = {"n": 0, "failed": len(v)}
            continue
        a = np.abs(good)
        allabs += list(a)
        (int_abs if float(k).is_integer() else frac_abs).extend(a)
        med_err = float(np.median(good))
        o.setdefault("_med", []).append(abs(med_err))
        o["by_shift"][str(k)] = {"n": len(good), "failed": len(v) - len(good),
                                 "median_err_frames": audit.jnum(med_err, 3),
                                 "bias_frames": audit.jnum(np.mean(good), 3),
                                 "mae_frames": audit.jnum(a.mean(), 3), "p95_abs_frames": audit.jnum(np.percentile(a, 95), 3),
                                 "max_abs_frames": audit.jnum(a.max(), 3)}
    meds = o.pop("_med", [])
    if allabs:
        o["dataset_median_level"] = {"max_abs_frames": audit.jnum(max(meds), 3) if meds else None,
                                     "mean_abs_frames": audit.jnum(np.mean(meds), 3) if meds else None,
                                     "max_abs_ms": audit.jnum(max(meds) / fps * 1000, 2) if meds else None}
        o["overall"] = {"mae_frames": audit.jnum(np.mean(allabs), 3), "mae_ms": audit.jnum(np.mean(allabs) / fps * 1000, 2),
                        "p95_abs_frames": audit.jnum(np.percentile(allabs, 95), 3),
                        "max_abs_frames": audit.jnum(np.max(allabs), 3),
                        "int_mae_frames": audit.jnum(np.mean(int_abs), 3) if int_abs else None,
                        "frac_mae_frames": audit.jnum(np.mean(frac_abs), 3) if frac_abs else None,
                        "within_0p25_frame": audit.jnum(np.mean(np.array(allabs) <= 0.25), 3),
                        "lost_after_shift": fails}
    return o


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repos", nargs="+")
    ap.add_argument("--out", default=os.path.join(audit.HERE, "report/validation.json"))
    ap.add_argument("--cache", default=os.path.join(audit.HERE, "cache"))
    a = ap.parse_args()
    allr = []
    if os.path.exists(a.out):
        allr = [r for r in json.load(open(a.out)) if r.get("repo_id") not in a.repos]
    for repo in a.repos:
        t = time.time()
        try:
            r = run(repo, a.cache)
        except Exception as e:
            r = {"repo_id": repo, "error": f"{type(e).__name__}: {e}"[:400]}
        r["seconds"] = round(time.time() - t, 1)
        allr.append(r)
        print(json.dumps({"repo": repo, "cmd": (r.get("cmd_state") or {}).get("overall"),
                          "video": {c: v.get("overall") for c, v in (r.get("video") or {}).items()},
                          "err": r.get("error")}, ensure_ascii=False), flush=True)
        json.dump(allr, open(a.out, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
