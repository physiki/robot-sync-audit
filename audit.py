#!/usr/bin/env python3
"""robot-sync-audit: measure timing consistency and sensor anomalies of one public LeRobot dataset.

Usage:  python audit.py <repo_id> --out results/ [--cache cache/] [--keep]

Output: one file, results/<owner>__<name>.json.
Measures: metadata (format, robot, fps, cameras, units, calibration, license), time axis (whether
timestamps are synthetic, dt and jitter, dropped/duplicated frames, video pts), command -> state lag,
video -> state offset, anomaly signals (frozen sensors or cameras, NaN / out of range, metadata stats
mismatch).
"""
import argparse
import json
import math
import os
import re
import shutil
import sys
import time
import traceback
from collections import Counter

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

import numpy as np
import pyarrow.parquet as pq

VERSION = "0.1.0"
HERE = os.path.dirname(os.path.abspath(__file__))

MAX_EPISODES = 50          # max episodes measured per dataset
MAX_EPISODES_V2 = 24       # v2.x has one file per episode, so fewer requests
DL_WORKERS = 3             # parallel downloads within one dataset
MAX_CAMS = 2
MAX_VIDEO_BYTES = 500 * 1024 ** 2   # per-camera video download cap
MAX_VIDEO_FRAMES = 15000            # per-camera decode cap (frames)
MAX_DATA_BYTES = 800 * 1024 ** 2
CORR_MIN = 0.3             # below this correlation the lag is undetermined
ME_WIDTH = 160             # downscaled width for motion energy
SMOOTH_S = 0.033           # Gaussian sigma (s) applied to both signals before the video lag search

ACTION_KEYS = ["action", "actions", "action.joints", "action.joint_position"]
STATE_KEYS = ["observation.state", "observation.states", "observation.joint_state", "state"]

SIM_RE = re.compile(r"(^|[^a-z])(sim|simulation|simulated|mujoco|isaac|pybullet|gazebo|sapien|maniskill|robosuite|"
                    r"libero|metaworld|meta_world|calvin|rlbench|robocasa|robotwin|mimicgen|gym|genesis|omnigibson|"
                    r"behavior)([^a-z]|$)", re.I)

# ---------------------------------------------------------------- hub helpers

from huggingface_hub import HfApi, hf_hub_download  # noqa: E402
from huggingface_hub.errors import (EntryNotFoundError, GatedRepoError, HfHubHTTPError,  # noqa: E402
                                    RepositoryNotFoundError, RemoteEntryNotFoundError)

API = HfApi()


def retry(fn, *a, tries=6, **k):
    delay = 15
    for i in range(tries):
        try:
            return fn(*a, **k)
        except (EntryNotFoundError, RemoteEntryNotFoundError, RepositoryNotFoundError, GatedRepoError):
            raise
        except HfHubHTTPError as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            if code in (429, 500, 502, 503, 504) and i < tries - 1:
                time.sleep(delay * (2 if code == 429 else 1))
                delay = min(delay * 2, 300)
                continue
            raise
        except (OSError, ConnectionError, TimeoutError):
            if i < tries - 1:
                time.sleep(delay)
                delay = min(delay * 2, 300)
                continue
            raise


class Fetcher:
    def __init__(self, repo, cache):
        self.repo, self.cache = repo, cache
        self.bytes = 0
        self.requests = 0
        self.local = {}

    def get(self, path):
        self.requests += 1
        p = retry(hf_hub_download, repo_id=self.repo, filename=path, repo_type="dataset", cache_dir=self.cache)
        try:
            self.bytes += os.path.getsize(p)
        except OSError:
            pass
        return p

    def try_get(self, path):
        try:
            return self.get(path)
        except (EntryNotFoundError, RemoteEntryNotFoundError):
            return None
        except HfHubHTTPError as e:
            if getattr(getattr(e, "response", None), "status_code", None) == 404:
                return None
            raise

    def get_many(self, paths, workers=None):
        from concurrent.futures import ThreadPoolExecutor
        paths = [p for p in dict.fromkeys(paths) if p not in self.local]
        if paths:
            with ThreadPoolExecutor(workers or DL_WORKERS) as ex:
                for p, loc in zip(paths, ex.map(self.try_get, paths)):
                    self.local[p] = loc
        return self.local

    def sizes(self, paths):
        out = {}
        for i in range(0, len(paths), 50):
            self.requests += 1
            for f in retry(API.get_paths_info, self.repo, paths[i:i + 50], repo_type="dataset"):
                out[f.path] = getattr(f, "size", None)
        return out


# ---------------------------------------------------------------- small utils

def jnum(x, nd=4):
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    if math.isnan(x) or math.isinf(x):
        return None
    return round(x, nd)


def qstats(v, scale=1.0, nd=2):
    v = np.asarray([x for x in v if x is not None and np.isfinite(x)], float)
    if len(v) == 0:
        return None
    v = v * scale
    q = np.percentile(v, [0, 10, 25, 50, 75, 90, 100])
    return {"n": int(len(v)), "min": jnum(q[0], nd), "p10": jnum(q[1], nd), "p25": jnum(q[2], nd),
            "median": jnum(q[3], nd), "p75": jnum(q[4], nd), "p90": jnum(q[5], nd), "max": jnum(q[6], nd),
            "mean": jnum(v.mean(), nd), "std": jnum(v.std(), nd)}


def flat_names(feat):
    n = feat.get("names")
    out = []

    def add(x):
        if isinstance(x, (list, tuple)):
            for y in x:
                add(y)
        elif isinstance(x, dict):
            for y in x.values():
                add(y)
        elif x is not None:
            out.append(str(x))
    if n is None:
        return None
    add(n)
    dim = int(np.prod(feat.get("shape") or [len(out)]))
    if len(out) != dim:
        return None
    return out


def feat_dim(feat):
    try:
        return int(np.prod(feat.get("shape") or [0]))
    except Exception:
        return None


NAME_DROP = {"pos", "position", "positions", "val", "value", "cmd", "command", "commanded", "target", "des", "desired",
             "goal", "action", "actions", "act", "obs", "observation", "state", "states", "measured", "meas", "actual",
             "current", "cur", "follower", "leader", "main"}


def norm_name(s):
    toks = [t for t in re.split(r"[^a-z0-9]+", s.lower()) if t and t not in NAME_DROP]
    return "_".join(toks) or s.lower()


UNIT_TOKENS = {"deg", "degs", "degree", "degrees", "rad", "rads", "radian", "radians", "m", "mm", "cm", "meter",
               "meters", "metre", "metres", "mps", "nm", "newton", "newtons", "percent", "pct", "ms", "hz"}
FRAME_TOKENS = {"world", "tcp", "base_frame", "base_link", "robot_base", "camera_frame", "frame", "wrt", "ee_frame"}
CART_TOKENS = {"x", "y", "z", "qx", "qy", "qz", "qw", "roll", "pitch", "yaw", "rx", "ry", "rz", "quat", "euler"}


def tokens(s):
    return [t for t in re.split(r"[^a-z0-9]+", s.lower()) if t]


def name_units(names):
    if not names:
        return {"has_unit": False, "has_frame": False, "kind": "unknown"}
    toks = [tokens(n) for n in names]
    flat = [t for ts in toks for t in ts]
    joined = " ".join(n.lower() for n in names)
    has_unit = any(t in UNIT_TOKENS for t in flat) or bool(re.search(r"\((rad|deg|m|mm)\)", joined))
    has_frame = any(t in FRAME_TOKENS for t in flat) or "base_frame" in joined or "_in_base" in joined
    cart = sum(1 for ts in toks if any(t in CART_TOKENS for t in ts))
    kind = "cartesian" if cart >= max(3, len(names) // 2) else ("mixed" if cart >= 3 else "joint")
    return {"has_unit": bool(has_unit), "has_frame": bool(has_frame), "kind": kind}


def cam_kind(key):
    k = key.lower()
    if "depth" in k:
        return "depth"
    if re.search(r"wrist|hand|gripper|eef|ee_|_ee|tcp|arm_cam|in_hand", k):
        return "wrist"
    return "fixed"


# ---------------------------------------------------------------- estimators

def xcorr_curve(x, y, lags):
    """c[L] = Pearson(x[t-L], y[t]); L > 0 means y lags x."""
    n = len(x)
    out = np.full(len(lags), np.nan)
    for i, L in enumerate(lags):
        if L >= 0:
            a, b = x[:n - L], y[L:]
        else:
            a, b = x[-L:], y[:n + L]
        if len(a) < 10:
            continue
        sa, sb = a.std(), b.std()
        if sa <= 0 or sb <= 0:
            continue
        out[i] = ((a - a.mean()) * (b - b.mean())).mean() / (sa * sb)
    return out


def peak(lags, c):
    if c is None or np.all(np.isnan(c)):
        return None
    i = int(np.nanargmax(c))
    if i == 0 or i == len(c) - 1 or np.isnan(c[i - 1]) or np.isnan(c[i + 1]):
        return {"lag": float(lags[i]), "corr": float(c[i]), "edge": True}
    y0, y1, y2 = c[i - 1], c[i], c[i + 1]
    den = y0 - 2 * y1 + y2
    d = 0.5 * (y0 - y2) / den if den < 0 else 0.0
    d = float(max(-0.5, min(0.5, d)))
    return {"lag": float(lags[i] + d), "corr": float(y1 - 0.25 * (y0 - y2) * d), "edge": False}


def lag_range(fps, neg_s, pos_s, min_frames=3):
    return np.arange(-max(min_frames, int(round(neg_s * fps))), max(min_frames, int(round(pos_s * fps))) + 1)


def moving_cols(V, S_range=None, rel=0.2):
    """Keep only the columns of the velocity matrix V(n, k) that move enough."""
    sd = V.std(axis=0)
    if S_range is not None:
        score = sd / (S_range + 1e-9)
    else:
        score = sd
    if not np.any(score > 0):
        return []
    return [j for j in range(V.shape[1]) if sd[j] > 1e-9 and score[j] >= rel * score.max()]


def cmd_lag_episode(A, S, fps):
    """Command (action) -> state lag. A, S are name-matched (n, k). Returns dict(status, lag, corr, curve)."""
    lags = lag_range(fps, 0.2, 1.0)
    n = len(A)
    if n < max(2 * fps, 3 * lags[-1], 20):
        return {"status": "undetermined", "reason": "episode too short"}, lags, None
    dA, dS = np.diff(A, axis=0), np.diff(S, axis=0)
    rng = S.max(axis=0) - S.min(axis=0)
    cols = [j for j in moving_cols(dS, rng) if dA[:, j].std() > 1e-9]
    if not cols:
        return {"status": "undetermined", "reason": "no motion"}, lags, None
    curves = [xcorr_curve(dA[:, j], dS[:, j], lags) for j in cols]
    c = np.nanmean(np.vstack(curves), axis=0)
    p = peak(lags, c)
    if p is None:
        return {"status": "undetermined", "reason": "correlation not computable"}, lags, c
    if p["corr"] < CORR_MIN:
        return {"status": "undetermined", "reason": "low correlation", "corr": p["corr"], "lag": p["lag"]}, lags, c
    if p["edge"]:
        return {"status": "undetermined", "reason": "peak at search edge", "corr": p["corr"], "lag": p["lag"]}, lags, c
    return {"status": "ok", "lag": p["lag"], "corr": p["corr"], "joints": len(cols)}, lags, c


def speed_norm(S):
    dS = np.diff(S, axis=0)
    rng = S.max(axis=0) - S.min(axis=0)
    cols = moving_cols(dS, rng, rel=0.05)
    if not cols:
        return None
    Z = dS[:, cols] / (dS[:, cols].std(axis=0) + 1e-12)
    return np.sqrt((Z ** 2).sum(axis=1))


def video_lag_episode(me, spd, fps):
    """Video motion energy (me, per row, from element 1 = diff-based) vs joint speed norm. L > 0 means video lags."""
    lags = lag_range(fps, 0.5, 0.5, min_frames=5)
    if spd is None:
        return {"status": "undetermined", "reason": "no motion"}, lags, None
    ok = np.isfinite(me) & np.isfinite(spd)
    if ok.sum() < max(2 * fps, 3 * lags[-1], 20):
        return {"status": "undetermined", "reason": "episode too short / too few video frames"}, lags, None
    if not ok.all():
        # fill gaps with the median (rare)
        me = np.where(np.isfinite(me), me, np.nanmedian(me))
        spd = np.where(np.isfinite(spd), spd, np.nanmedian(spd))
    if me.std() <= 0:
        return {"status": "undetermined", "reason": "no video change"}, lags, None
    sig = SMOOTH_S * fps
    if sig >= 0.5:
        # same symmetric window on both signals (peak position unchanged, only frame-level noise reduced)
        from scipy.ndimage import gaussian_filter1d
        me = gaussian_filter1d(me.astype(float), sig)
        spd = gaussian_filter1d(spd.astype(float), sig)
    c = xcorr_curve(spd, me, lags)
    p = peak(lags, c)
    if p is None:
        return {"status": "undetermined", "reason": "correlation not computable"}, lags, c
    if p["corr"] < CORR_MIN:
        return {"status": "undetermined", "reason": "low correlation", "corr": p["corr"], "lag": p["lag"]}, lags, c
    if p["edge"]:
        return {"status": "undetermined", "reason": "peak at search edge", "corr": p["corr"], "lag": p["lag"]}, lags, c
    return {"status": "ok", "lag": p["lag"], "corr": p["corr"]}, lags, c


def aggregate(eps, curves, lags, fps):
    ok = [e for e in eps if e.get("status") == "ok"]
    reasons = Counter(e.get("reason", "?") for e in eps if e.get("status") != "ok")
    res = {"n_episodes": len(eps), "n_ok": len(ok), "undetermined_reasons": dict(reasons)}
    if curves:
        pc = np.nanmean(np.vstack(curves), axis=0)
        p = peak(lags, pc)
        if p:
            res["pooled"] = {"lag_frames": jnum(p["lag"], 3), "lag_ms": jnum(p["lag"] / fps * 1000, 1),
                             "corr": jnum(p["corr"], 3), "edge": p["edge"]}
    if len(ok) >= 3 and len(ok) >= 0.3 * len(eps):
        lag = np.array([e["lag"] for e in ok])
        res["status"] = "ok"
        res["lag_frames"] = qstats(lag, 1.0, 3)
        res["lag_ms"] = qstats(lag, 1000.0 / fps, 1)
        res["corr"] = qstats([e["corr"] for e in ok], 1.0, 3)
    else:
        res["status"] = "undetermined"
        top = reasons.most_common(1)
        res["reason"] = (f"determined episodes {len(ok)}/{len(eps)}" + (f", main reason: {top[0][0]}" if top else ""))
    return res


# ---------------------------------------------------------------- video

def decode_motion(path, t_lo, t_hi, fps, max_frames):
    """For video frames in [t_lo, t_hi]: time (pts, s), motion energy and brightness."""
    import av
    c = av.open(path)
    try:
        s = c.streams.video[0]
        try:
            s.codec_context.thread_type = "AUTO"
        except Exception:
            s.thread_type = "AUTO"
        cc = s.codec_context
        info = {"codec": cc.name, "width": cc.width, "height": cc.height,
                "avg_rate": jnum(float(s.average_rate), 3) if s.average_rate else None,
                "stream_frames": int(s.frames or 0), "time_base": str(s.time_base),
                "start_time": jnum(float(s.start_time * s.time_base), 4) if s.start_time is not None else None}
        tb = float(s.time_base)
        if t_lo > 3.0:
            c.seek(int(max(0.0, t_lo - 1.0) / tb), stream=s, backward=True, any_frame=False)
        w = ME_WIDTH
        h = max(2, int(round(cc.height * w / max(1, cc.width) / 2)) * 2) if cc.width else 120
        T, ME, BR = [], [], []
        prev = None
        info["truncated"] = False
        for fr in c.decode(s):
            t = float(fr.pts * tb) if fr.pts is not None else (fr.time or 0.0)
            if t > t_hi + 1.5 / fps:
                break
            g = fr.reformat(width=w, height=h, format="gray").to_ndarray().astype(np.int16)
            if t >= t_lo - 1.5 / fps:
                T.append(t)
                ME.append(float(np.abs(g - prev).mean()) if prev is not None else np.nan)
                BR.append(float(g.mean()))
                if len(T) >= max_frames + 2:
                    info["truncated"] = True
                    break
            prev = g
        return info, np.array(T), np.array(ME), np.array(BR)
    finally:
        c.close()


def pts_stats(T, fps):
    if len(T) < 3:
        return None
    d = np.diff(T)
    nom = 1.0 / fps
    return {"n": int(len(T)), "median_s": jnum(np.median(d), 6), "std_ms": jnum(d.std() * 1000, 3),
            "min_s": jnum(d.min(), 6), "max_s": jnum(d.max(), 6),
            "distinct_intervals": int(len(np.unique(np.round(d, 5)))),
            "gaps_gt_1p5": int((d > 1.5 * nom).sum()), "dups_lt_0p5": int((d < 0.5 * nom).sum()),
            "constant": bool(d.std() < 1e-4)}


# ---------------------------------------------------------------- loaders

def read_cols(path, cols, eps=None):
    """Read only the needed parquet columns into numpy. List columns become (n, d) float64; sampled episodes only."""
    import pyarrow as pa
    pf = pq.ParquetFile(path)
    have = set(pf.schema_arrow.names)
    use = [c for c in cols if c in have]
    if eps is not None and "episode_index" in have:
        t = pq.read_table(path, columns=use, filters=[("episode_index", "in", [int(x) for x in eps])])
    else:
        t = pf.read(columns=use)
    out = {}
    islist = lambda ty: pa.types.is_list(ty) or pa.types.is_large_list(ty) or pa.types.is_fixed_size_list(ty)
    for c in use:
        col = t.column(c).combine_chunks()
        n = len(col)
        if islist(col.type):
            flat = col.flatten()
            while islist(flat.type):
                flat = flat.flatten()
            arr = flat.to_numpy(zero_copy_only=False).astype(np.float64)
            if n and arr.size % n == 0 and col.null_count == 0:
                out[c] = arr.reshape(n, -1)
            else:
                out[c] = stack(col.to_pylist())
        else:
            out[c] = col.to_numpy(zero_copy_only=False)
    for c in ("timestamp", "frame_index", "episode_index", "index"):
        if c in out and out[c].ndim == 2:
            out[c] = out[c][:, 0]
    return out


def unwrap_angles(X):
    """Unwrap columns in [-pi, pi] that jump by ~2*pi (angle wrap). Used for speed and lag."""
    X = X.copy()
    for j in range(X.shape[1]):
        c = X[:, j]
        if not np.isfinite(c).all() or len(c) < 3:
            continue
        if c.min() >= -np.pi - 0.05 and c.max() <= np.pi + 0.05:
            d = np.abs(np.diff(c))
            if (d > np.pi).any():
                X[:, j] = np.unwrap(c)
    return X


def take(d, mask):
    return {k: v[mask] for k, v in d.items()}


def stack(col):
    return np.stack([np.asarray(x if x is not None else np.nan, dtype=np.float64).reshape(-1) for x in col])



def readme_flags(text):
    if not text:
        return None
    body = re.sub(r"^---.*?---", "", text, count=1, flags=re.S)
    # ignore the info.json block pasted into the default LeRobot card
    # (the Korean words below match Korean READMEs: 단위 = units, 좌표 = coordinate frame, 보정 = calibration)
    body_wo = re.sub(r"```json.*?```", "", body, flags=re.S)
    low = body_wo.lower()
    return {
        "chars": len(body),
        "template_only": ("this dataset was created using" in low and len(body_wo) < 1500),
        "units": bool(re.search(r"\b(radian|radians|degree|degrees|in rad\b|in deg\b|meters?\b|metres?\b|millimet|"
                                r"units?\b|단위)", low)),
        "frame": bool(re.search(r"(coordinate (frame|system)|base frame|world frame|camera frame|reference frame|"
                                r"robot base|좌표)", low)),
        "calibration": bool(re.search(r"calibrat|보정", low)),
        "sim": bool(SIM_RE.search(low)) and bool(re.search(r"simulat|mujoco|isaac|pybullet|maniskill|robosuite|libero", low)),
        "human_video": bool(re.search(r"egocentric|first-person|human demonstration video", low)),
    }


# ---------------------------------------------------------------- main audit

def audit(repo, out_dir, cache_root, keep=False):
    t0 = time.time()
    timing = {}
    res = {"repo_id": repo, "auditor_version": VERSION, "audited_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
           "status": "running"}
    cache = os.path.join(cache_root, repo.replace("/", "__"))
    fx = Fetcher(repo, cache)
    try:
        _audit(repo, res, fx, timing)
        res["status"] = "ok"
    except Exception as e:  # record the reason and move on
        res["status"] = "failed"
        res["error"] = f"{type(e).__name__}: {e}"[:600]
        res["traceback"] = traceback.format_exc().strip().splitlines()[-1]  # last line only (no local paths)
    finally:
        if not keep:
            shutil.rmtree(cache, ignore_errors=True)
    timing["total"] = round(time.time() - t0, 1)
    res["timing_s"] = timing
    res["download"] = {"bytes": fx.bytes, "requests": fx.requests}
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, repo.replace("/", "__") + ".json")
    tmp = out + ".tmp"
    with open(tmp, "w") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=lambda o: jnum(o) if isinstance(o, (np.floating,)) else (int(o) if isinstance(o, np.integer) else str(o)))
    os.replace(tmp, out)
    return res


def load_plan(repo, fx, res, timing):
    """Read metadata, download the sample and return per-episode arrays. Also used by validate.py."""
    t = time.time()
    # ---- hub info
    try:
        di = retry(API.dataset_info, repo)
        card = di.card_data.to_dict() if getattr(di, "card_data", None) else {}
        siblings = [s.rfilename for s in (di.siblings or [])]
        lic = card.get("license") or next((x.split(":", 1)[1] for x in (di.tags or []) if x.startswith("license:")), None)
        res["hub"] = {"downloads": di.downloads, "likes": di.likes, "gated": di.gated, "license": lic,
                      "tags": [x for x in (di.tags or []) if not x.startswith(("region:", "format:", "library:"))][:30],
                      "n_files": len(siblings), "last_modified": str(di.last_modified)}
    except (GatedRepoError,) as e:
        raise RuntimeError(f"gated: {e}")
    calib_files = [s for s in siblings if re.search(r"calib", s, re.I)][:10]

    info = json.load(open(fx.get("meta/info.json")))
    ver = str(info.get("codebase_version", "?"))
    fps = float(info.get("fps") or 0)
    feats = info.get("features", {})
    meta = {"codebase_version": ver, "robot_type": info.get("robot_type"), "fps": fps,
            "total_episodes": info.get("total_episodes"), "total_frames": info.get("total_frames"),
            "calibration_files": calib_files,
            "calibration_in_info": [k for k in info if "calib" in k.lower()]}
    res["meta"] = meta
    if not ver.startswith(("v2", "v3")):
        raise RuntimeError(f"unsupported format {ver}")
    if fps <= 0:
        raise RuntimeError("no fps")

    akey = next((k for k in ACTION_KEYS if k in feats), None)
    skey = next((k for k in STATE_KEYS if k in feats), None)
    meta["action_key"], meta["state_key"] = akey, skey
    cams = [k for k, v in feats.items() if v.get("dtype") == "video"]
    img_feats = [k for k, v in feats.items() if v.get("dtype") == "image"]
    cam_meta = {}
    for k in cams:
        vi = (feats[k].get("info") or feats[k].get("video_info") or {})
        sh = feats[k].get("shape") or []
        cam_meta[k] = {"kind": cam_kind(k) if not vi.get("video.is_depth_map") else "depth",
                       "codec": vi.get("video.codec"), "height": vi.get("video.height", sh[0] if len(sh) == 3 else None),
                       "width": vi.get("video.width", sh[1] if len(sh) == 3 else None),
                       "fps": vi.get("video.fps"), "pix_fmt": vi.get("video.pix_fmt")}
    meta["cameras"] = cam_meta
    meta["n_cameras"] = len(cams)
    meta["image_features_in_parquet"] = img_feats
    an = flat_names(feats[akey]) if akey else None
    sn = flat_names(feats[skey]) if skey else None
    meta["action_dim"] = feat_dim(feats[akey]) if akey else None
    meta["state_dim"] = feat_dim(feats[skey]) if skey else None
    meta["action_names"], meta["state_names"] = an, sn
    ua, us = name_units(an), name_units(sn)
    extra = json.dumps({k: {kk: vv for kk, vv in feats[k].items() if kk not in ("names", "shape", "dtype")}
                        for k in (akey, skey) if k}, ensure_ascii=False).lower()
    meta["units_in_names"] = ua["has_unit"] or us["has_unit"] or bool(re.search(r'"units?"', extra))
    meta["frame_in_names"] = ua["has_frame"] or us["has_frame"] or bool(re.search(r'"(frame|coordinate)', extra))
    meta["action_kind"], meta["state_kind"] = ua["kind"], us["kind"]
    sim_hits = [x for x in [str(info.get("robot_type") or ""), repo] if SIM_RE.search(x)]
    meta["sim_suspect"] = bool(sim_hits)

    rp = fx.try_get("README.md")
    meta["readme"] = readme_flags(open(rp, errors="replace").read() if rp else None)
    meta["calibration_declared"] = bool(calib_files or meta["calibration_in_info"] or
                                        (meta["readme"] or {}).get("calibration"))
    timing["meta"] = round(time.time() - t, 1)

    if not akey or not skey:
        raise RuntimeError("no action or observation.state")

    # ---- pick the sample
    t = time.time()
    use_cams = [k for k in cams if cam_meta[k]["kind"] != "depth"]
    if len(use_cams) > MAX_CAMS:
        wr = [k for k in use_cams if cam_meta[k]["kind"] == "wrist"]
        fx_ = [k for k in use_cams if cam_meta[k]["kind"] != "wrist"]
        use_cams = (fx_[:1] + wr[:1]) if (wr and fx_) else use_cams[:MAX_CAMS]
    plan = {"version": ver, "fps": fps, "akey": akey, "skey": skey, "an": an, "sn": sn, "cams": use_cams}
    cols = [akey, skey, "timestamp", "frame_index", "episode_index", "index"]
    episodes = []   # list of dict(ep, df rows)
    stats_meta = {}  # ep -> {key: {min,max,mean,std}}
    video_jobs = {}  # cam -> list of (path_in_repo, [(ep, from_ts, to_ts, n)])
    sample = {"data_files": [], "video_files": {}, "skipped_cams": {}}

    if ver.startswith("v3"):
        import pandas as pd
        ep_files = sorted(s for s in siblings if s.startswith("meta/episodes/") and s.endswith(".parquet"))
        if not ep_files:
            raise RuntimeError("no meta/episodes files")
        em = pq.read_table(fx.get(ep_files[0])).to_pandas(ignore_metadata=True)
        em = em.sort_values("episode_index")
        first_files = list(dict.fromkeys(zip(em["data/chunk_index"], em["data/file_index"])))
        chosen = first_files[:1]
        if (em[["data/chunk_index", "data/file_index"]].apply(tuple, axis=1) == chosen[0]).sum() < 10 and len(first_files) > 1:
            chosen = first_files[:2]
        sel = em[em[["data/chunk_index", "data/file_index"]].apply(tuple, axis=1).isin(chosen)].head(MAX_EPISODES)
        dpaths = [info["data_path"].format(chunk_index=int(c), file_index=int(f)) for c, f in chosen]
        sz = fx.sizes(dpaths)
        if sum(v or 0 for v in sz.values()) > MAX_DATA_BYTES:
            raise RuntimeError(f"data files too large {sum(v or 0 for v in sz.values()) / 1e6:.0f}MB")
        parts = []
        want = [int(x) for x in sel["episode_index"]]
        for p in dpaths:
            parts.append(read_cols(fx.get(p), cols, want))
            sample["data_files"].append(p)
        df = {k: np.concatenate([q[k] for q in parts if k in q]) for k in parts[0]}
        del parts
        if "episode_index" not in df:
            raise RuntimeError("no episode_index column")
        for _, r in sel.iterrows():
            e = int(r["episode_index"])
            mask = df["episode_index"] == e
            if not mask.any():
                continue
            d = take(df, mask)
            episodes.append({"ep": e, "df": d, "length_meta": int(r.get("length", mask.sum()))})
            st = {}
            for key in (akey, skey):
                st[key] = {m: r.get(f"stats/{key}/{m}") for m in ("min", "max", "mean", "std")}
            stats_meta[e] = st
        del df
        # video: per camera, only the file holding the first sampled episode
        for cam in use_cams:
            ck, fk = f"videos/{cam}/chunk_index", f"videos/{cam}/file_index"
            if ck not in sel.columns:
                sample["skipped_cams"][cam] = "no video location in episode meta"
                continue
            files = list(dict.fromkeys((int(r[ck]), int(r[fk])) for _, r in sel.iterrows()))[:20]
            vps = {f: info["video_path"].format(video_key=cam, chunk_index=f[0], file_index=f[1]) for f in files}
            szv = fx.sizes(list(vps.values()))
            if (szv.get(vps[files[0]]) or 0) > MAX_VIDEO_BYTES:
                sample["skipped_cams"][cam] = f"video file {(szv.get(vps[files[0]]) or 0) / 1e6:.0f}MB > 500MB"
                continue
            jobs, tot_f, tot_b = [], 0, 0
            for f in files:
                vp = vps[f]
                b = szv.get(vp) or 0
                if jobs and tot_b + b > MAX_VIDEO_BYTES:
                    break
                items = []
                for _, r in sel.iterrows():
                    if (int(r[ck]), int(r[fk])) != f:
                        continue
                    n = int(r.get("length", 0))
                    if (jobs or items) and tot_f + n > MAX_VIDEO_FRAMES:
                        break
                    items.append((int(r["episode_index"]), float(r[f"videos/{cam}/from_timestamp"]),
                                  float(r[f"videos/{cam}/to_timestamp"]), n))
                    tot_f += n
                if items:
                    jobs.append((vp, items))
                    tot_b += b
                if tot_f >= MAX_VIDEO_FRAMES:
                    break
            video_jobs[cam] = jobs
    else:
        # v2.x: one file per episode
        ep_lines = [json.loads(l) for l in open(fx.get("meta/episodes.jsonl")) if l.strip()]
        ep_lines.sort(key=lambda x: x["episode_index"])
        if not ep_lines:
            raise RuntimeError("episode list empty")
        k = min(MAX_EPISODES_V2, len(ep_lines))
        idx = np.unique(np.linspace(0, len(ep_lines) - 1, k).round().astype(int))
        pick = [ep_lines[i] for i in idx]
        cs = int(info.get("chunks_size") or 1000)
        dpaths = {e["episode_index"]: info["data_path"].format(episode_chunk=e["episode_index"] // cs,
                                                               episode_index=e["episode_index"]) for e in pick}
        vpaths = {cam: {e["episode_index"]: info["video_path"].format(episode_chunk=e["episode_index"] // cs,
                                                                     video_key=cam, episode_index=e["episode_index"])
                        for e in pick} for cam in use_cams} if info.get("video_path") else {}
        allp = list(dpaths.values()) + [p for d in vpaths.values() for p in d.values()]
        sz = fx.sizes(allp)
        if sum(sz.get(p) or 0 for p in dpaths.values()) > MAX_DATA_BYTES:
            raise RuntimeError("data files too large")
        fx.get_many([p for p in dpaths.values() if p in sz])
        for e in pick:
            p = dpaths[e["episode_index"]]
            if p not in sz:
                continue
            if not fx.local.get(p):
                continue
            d = read_cols(fx.local[p], cols)
            sample["data_files"].append(p)
            episodes.append({"ep": e["episode_index"], "df": d,
                             "length_meta": int(e.get("length", len(next(iter(d.values())))))})
        # per-episode stats (v2.1)
        es = fx.try_get("meta/episodes_stats.jsonl")
        if es:
            want = {e["ep"] for e in episodes}
            for l in open(es):
                if not l.strip():
                    continue
                o = json.loads(l)
                if o.get("episode_index") in want:
                    stats_meta[o["episode_index"]] = {key: o.get("stats", {}).get(key, {}) for key in (akey, skey)}
        for cam in use_cams:
            items, tot, byts = [], 0, 0
            for e in episodes:
                vp = vpaths.get(cam, {}).get(e["ep"])
                if vp is None or vp not in sz:
                    continue
                n = len(next(iter(e["df"].values())))
                if items and (tot + n > MAX_VIDEO_FRAMES or byts + (sz[vp] or 0) > MAX_VIDEO_BYTES):
                    break
                items.append((vp, [(e["ep"], 0.0, None, n)]))
                tot += n
                byts += sz[vp] or 0
            if items:
                video_jobs[cam] = items
            else:
                sample["skipped_cams"][cam] = "no video file"
    gstats = fx.try_get("meta/stats.json")
    plan["global_stats"] = json.load(open(gstats)) if gstats else None
    plan["stats_meta"] = stats_meta
    timing["data"] = round(time.time() - t, 1)
    if not episodes:
        raise RuntimeError("no sampled episodes")

    # ---- to arrays
    for e in episodes:
        d = e.pop("df")
        if akey not in d or skey not in d:
            raise RuntimeError("no action/state columns in parquet")
        if "frame_index" in d:
            d = take(d, np.argsort(d["frame_index"], kind="stable"))
        A, S = np.asarray(d[akey], np.float64), np.asarray(d[skey], np.float64)
        e["A_raw"] = A.reshape(len(A), -1)
        e["S_raw"] = S.reshape(len(S), -1)
        e["A"] = unwrap_angles(e["A_raw"])
        e["S"] = unwrap_angles(e["S_raw"])
        e["ts"] = np.asarray(d["timestamp"], np.float64) if "timestamp" in d else None
        e["fi"] = np.asarray(d["frame_index"], np.int64) if "frame_index" in d else None
        e["n"] = len(e["A"])
        e["me"] = {}
    plan["episodes"] = episodes

    # ---- video
    t = time.time()
    by_ep = {e["ep"]: e for e in episodes}
    cam_out = {}
    for cam, jobs in video_jobs.items():
        if fps and cam_meta[cam].get("fps") and abs(float(cam_meta[cam]["fps"]) - fps) > 0.01:
            cam_meta[cam]["fps_mismatch"] = True
        paths = [j[0] for j in jobs]
        szs = fx.sizes(paths)
        if ver.startswith("v3") and (szs.get(paths[0]) or 0) > MAX_VIDEO_BYTES:
            sample["skipped_cams"][cam] = f"video file {szs.get(paths[0]) / 1e6:.0f}MB > 500MB"
            continue
        co = {"pts": [], "match": [], "dup_frames": 0, "frames": 0, "black_frames": 0, "decoded_info": None,
              "bytes": int(sum(v or 0 for v in szs.values()))}
        allT = []
        for vp, items in jobs:
            if ver.startswith("v2") and vp not in fx.local:
                # download the remaining episode videos of this camera at once
                fx.get_many([j[0] for j in jobs])
            local = fx.local.get(vp) or fx.get(vp)
            if not os.path.exists(local):  # a file with the same content was deleted earlier
                local = fx.get(vp)
            lo = min(it[1] for it in items)
            hi = max((it[2] if it[2] is not None else it[1] + (it[3] + 2) / fps) for it in items)
            cap = int(min(sum(it[3] for it in items) + 10, 60000))
            vinfo, T, ME, BR = decode_motion(local, lo, hi, fps, cap)
            co["decoded_info"] = co["decoded_info"] or vinfo
            co["frames"] += len(T)
            co["dup_frames"] += int(np.nansum(ME == 0))
            co["black_frames"] += int((BR < 3).sum())
            if ver.startswith("v2"):
                allT.append(T)
            else:
                allT.append(T)
            for ep, fr_ts, to_ts, n in items:
                e = by_ep.get(ep)
                if e is None or len(T) == 0:
                    continue
                rel = e["ts"]
                target = fr_ts + rel
                j = np.clip(np.searchsorted(T, target), 1, len(T) - 1) if len(T) > 1 else np.zeros(len(target), int)
                if len(T) > 1:
                    j = np.where(np.abs(T[j - 1] - target) <= np.abs(T[j] - target), j - 1, j)
                diff = np.abs(T[j] - target)
                # if decoding stopped at the cap, later rows count as 'not checked' (not as missing frames)
                seen = target <= T[-1] + 0.5 / fps if vinfo.get("truncated") else np.ones(len(target), bool)
                me_row = ME[j].copy()
                me_row[(diff > 0.5 / fps) | ~seen] = np.nan
                e["me"][cam] = me_row
                # video frame count (inside the episode window) vs data rows
                if vinfo.get("truncated") and not seen.all():
                    nv = None
                elif to_ts is not None:
                    nv = int(((T >= fr_ts - 0.5 / fps) & (T < to_ts - 0.5 / fps)).sum())
                else:
                    nv = len(T)
                dseen = diff[seen]
                co["match"].append({"ep": ep, "rows": n, "video_frames": nv, "rows_checked": int(seen.sum()),
                                    "rows_off_1e-4s": int((dseen > 1e-4).sum()),
                                    "rows_no_frame": int((dseen > 0.5 / fps).sum()),
                                    "max_off_ms": jnum(dseen.max() * 1000, 3) if len(dseen) else None})
                if (to_ts is None) and len(T) and not vinfo.get("truncated") and abs(T[-1] - T[0] - (n - 1) / fps) > 2 / fps:
                    co.setdefault("duration_mismatch_eps", []).append(ep)
            del T, ME, BR
            try:
                if ver.startswith("v3"):
                    real = os.path.realpath(local)  # for large v3 videos also delete the cached blob to save disk
                    os.remove(local)
                    if real != local and os.path.exists(real):
                        os.remove(real)
            except OSError:
                pass
        co["pts"] = [pts_stats(T, fps) for T in allT if len(T) > 2]
        cam_out[cam] = co
    plan["cam_out"] = cam_out
    plan["sample"] = sample
    plan["cam_meta"] = cam_meta
    timing["video"] = round(time.time() - t, 1)
    return plan


def match_joints(an, sn, adim, sdim):
    """Pair the same joints in action and state. Returns (ai, si, method) or (None, None, reason)."""
    if an and sn:
        na, ns = [norm_name(x) for x in an], [norm_name(x) for x in sn]
        if na == ns:
            pairs = list(range(len(na)))
            return pairs, pairs, "same names"
        common = [x for x in na if x in ns]
        if len(common) >= 2 and len(set(common)) == len(common):
            return [na.index(x) for x in common], [ns.index(x) for x in common], f"partial name match ({len(common)})"
        if adim == sdim:
            # names differ but dims match: if the names say different spaces (e.g. joint vs Cartesian), undetermined
            ka, ks = name_units(an)["kind"], name_units(sn)["kind"]
            if ka != ks:
                return None, None, f"action ({ka}) and state ({ks}) in different spaces"
            pairs = list(range(adim))
            return pairs, pairs, "names differ, same dims, matched by order"
        return None, None, "action/state names and dims do not match"
    if adim and adim == sdim:
        pairs = list(range(adim))
        return pairs, pairs, "no names, same dims, matched by order"
    return None, None, f"action ({adim})/state ({sdim}) dims differ, no names"


SPIKE_RULE = "v3"  # exceeds both 20% of range and 10x the usual step, then returns at once
QUAT_RE = re.compile(r"(^|[^a-z])(q[xyzw]|r[xyzw]|quat[a-z_]*|qw|qx|qy|qz)([^a-z]|$)", re.I)


def state_spikes(eps, names):
    """State values that jump for a single frame and come back (more than 20% of the p1-p99 range), and quaternion sign flips."""
    S_all = np.vstack([e["S"] for e in eps])
    if len(S_all) < 5:
        return {"count": 0, "quat_flips": 0}
    lo, hi = np.nanpercentile(S_all, 1, axis=0), np.nanpercentile(S_all, 99, axis=0)
    rng = hi - lo
    ok_dim = [j for j in range(S_all.shape[1])
              if rng[j] > 1e-6 and len(np.unique(S_all[:, j][:5000])) > 10]
    qd = [j for j in range(S_all.shape[1]) if names and QUAT_RE.search(names[j])]
    qd = qd if len(qd) in (4, 8) else []
    # usual one-frame change (median of non-zero |delta|), so jitter on noise-only joints is not counted as a spike
    step = np.zeros(S_all.shape[1])
    for j in ok_dim:
        dd = np.concatenate([np.abs(np.diff(e["S"][:, j])) for e in eps if len(e["S"]) > 2])
        dd = dd[dd > 0]
        step[j] = np.median(dd) if len(dd) else 0.0
    by_dim, ex, count, qflips = Counter(), {}, 0, 0
    for e in eps:
        S = e["S"]
        if len(S) < 5:
            continue
        for j in ok_dim:
            if j in qd:
                continue
            c = S[:, j]
            up = c[1:-1] - c[:-2]
            dn = c[2:] - c[1:-1]
            thr = max(0.2 * rng[j], 10 * step[j])
            m = (np.abs(up) > thr) & (np.abs(dn) > thr) & (np.sign(up) != np.sign(dn)) & \
                (np.abs(c[2:] - c[:-2]) < 0.25 * np.abs(up))
            k = int(m.sum())
            if k:
                nm = names[j] if names else j
                by_dim[nm] += k
                count += k
                if nm not in ex:
                    i = int(np.where(m)[0][0]) + 1
                    ex[nm] = {"ep": e["ep"], "frame": i, "values": [jnum(x, 4) for x in c[max(0, i - 1):i + 2]],
                              "range_p1_p99": jnum(rng[j], 4), "typical_step": jnum(step[j], 5)}
        if len(qd) == 4:
            Q = S[:, qd]
            flip = np.linalg.norm(Q[1:] + Q[:-1], axis=1) < 0.2 * np.linalg.norm(Q[1:] - Q[:-1], axis=1)
            qflips += int(flip.sum())
    return {"count": count, "by_dim": dict(by_dim.most_common(6)),
            "examples": {k: ex[k] for k, _ in by_dim.most_common(3)},
            "quat_flips": qflips, "dims_checked": len(ok_dim), "rule": SPIKE_RULE}


def drop_gripper(names, idx):
    if not names:
        return idx
    keep = [i for i in idx if not re.search(r"grip|finger|hand_open|claw", names[i], re.I)]
    return keep if len(keep) >= 1 else idx


def analyze(plan, res, timing):
    t = time.time()
    fps = plan["fps"]
    eps = plan["episodes"]
    ver = plan["version"]
    an, sn = plan["an"], plan["sn"]
    A0 = eps[0]["A"]
    S0 = eps[0]["S"]
    adim, sdim = A0.shape[1], S0.shape[1]
    sample = plan["sample"]
    sample.update({"episodes": len(eps), "frames": int(sum(e["n"] for e in eps)),
                   "episode_ids": [e["ep"] for e in eps][:60], "cameras_measured": list(plan["cam_out"])})
    res["sample"] = sample
    res["meta"]["cameras"] = plan["cam_meta"]

    # ---------------- time axis
    devs, dts, fi_gaps, nonmono, len_mismatch = [], [], 0, 0, 0
    for e in eps:
        ts, fi = e["ts"], e["fi"]
        if ts is None or fi is None:
            continue
        dev = np.abs((ts - ts[0]) - (fi - fi[0]) / fps)
        devs.append(float(dev.max()))
        dts.append(np.diff(ts))
        fi_gaps += int((np.diff(fi) != 1).sum())
        nonmono += int((np.diff(ts) <= 0).sum())
        if e["length_meta"] != e["n"]:
            len_mismatch += 1
    tm = {}
    if devs:
        maxdev = max(devs)
        tm["max_dev_from_index_over_fps_s"] = jnum(maxdev, 7)
        tm["synthetic"] = bool(maxdev < 5e-4)
        # if not synthetic: are intervals integer multiples of 1/fps (on grid, frames cut out) or real clock times (off-grid jitter)?
        dd = np.concatenate(dts) if dts else np.array([])
        if len(dd):
            k = np.maximum(1, np.round(dd * fps))
            on = np.abs(dd - k / fps) < 5e-4
            tm["dt_on_fps_grid_frac"] = jnum(on.mean(), 4)
        if tm["synthetic"]:
            tm["ts_class"] = "computed"
        elif len(dd) and tm.get("dt_on_fps_grid_frac", 0) > 0.99:
            tm["ts_class"] = "computed (on grid, dropped frames or start offset)"
        else:
            tm["ts_class"] = "real clock (off-grid intervals)"
        tm["starts_at_zero"] = bool(all(abs(e["ts"][0]) < 1e-6 for e in eps if e["ts"] is not None))
        d = np.concatenate(dts) if dts else np.array([])
        if len(d):
            nom = 1.0 / fps
            tm["dt"] = {"median_ms": jnum(np.median(d) * 1000, 3), "mean_ms": jnum(d.mean() * 1000, 3),
                        "std_ms": jnum(d.std() * 1000, 3), "p1_ms": jnum(np.percentile(d, 1) * 1000, 3),
                        "p99_ms": jnum(np.percentile(d, 99) * 1000, 3), "max_ms": jnum(d.max() * 1000, 3),
                        "dropped_gt_1p5": int((d > 1.5 * nom).sum()), "dup_lt_0p5": int((d < 0.5 * nom).sum()),
                        "n": int(len(d))}
            tm["fps_mismatch"] = bool(abs(np.median(d) - nom) > 0.05 * nom)
        tm["frame_index_gaps"] = fi_gaps
        tm["nonmonotonic"] = nonmono
    tm["episode_length_mismatch"] = len_mismatch
    # video frame count and pts
    vt = {}
    for cam, co in plan["cam_out"].items():
        m = co["match"]
        p = [x for x in co["pts"] if x]
        mk = [x for x in m if x["video_frames"] is not None]
        vt[cam] = {"episodes": len(mk), "episodes_truncated": len(m) - len(mk),
                   "frame_count_equal": int(sum(1 for x in mk if x["video_frames"] == x["rows"])),
                   "frame_count_diff_max": int(max((abs(x["video_frames"] - x["rows"]) for x in mk), default=0)),
                   "rows_off_1e-4s": int(sum(x["rows_off_1e-4s"] for x in m)),
                   "rows_no_frame": int(sum(x["rows_no_frame"] for x in m)),
                   "rows": int(sum(x["rows"] for x in m)),
                   "pts_constant": bool(p and all(x["constant"] for x in p)),
                   "pts_gaps": int(sum(x["gaps_gt_1p5"] for x in p)), "pts_dups": int(sum(x["dups_lt_0p5"] for x in p)),
                   "pts_std_ms_max": jnum(max((x["std_ms"] for x in p), default=None), 3),
                   "pts_median_s": jnum(np.median([x["median_s"] for x in p]) if p else None, 6),
                   "duration_mismatch_eps": co.get("duration_mismatch_eps", [])[:20]}
    tm["video"] = vt
    res["time"] = tm

    # ---------------- command -> state lag
    t1 = time.time()
    ai, si, how = match_joints(an, sn, adim, sdim)
    lag = {"match": how}
    if ai is None:
        lag.update({"status": "undetermined", "reason": how})
    else:
        names_for = sn if sn else None
        keep = drop_gripper(names_for, list(range(len(si))) if not names_for else si)
        if names_for:
            sel = [k for k, s in enumerate(si) if s in keep]
        else:
            sel = list(range(len(si)))
        ai2, si2 = [ai[k] for k in sel], [si[k] for k in sel]
        lag["joints_used"] = [sn[s] for s in si2] if sn else len(si2)
        per, curves, lags = [], [], None
        copy_frac, prevcopy_frac, prev2_frac = [], [], []
        dim_eq = np.zeros((3, len(si2)))
        dim_n = np.zeros(3)
        for e in eps:
            A, S = e["A"][:, ai2], e["S"][:, si2]
            if not (np.isfinite(A).all() and np.isfinite(S).all()):
                A = np.nan_to_num(A)
                S = np.nan_to_num(S)
            r, lags, c = cmd_lag_episode(A, S, fps)
            r["ep"] = e["ep"]
            per.append(r)
            if c is not None and r["status"] == "ok":
                curves.append(c)
            Ar, Sr = e["A_raw"][:, ai2], e["S_raw"][:, si2]
            eq = lambda a, b: np.all(np.abs(a - b) <= 1e-6 + 1e-5 * np.abs(b), axis=1)
            copy_frac.append(float(np.mean(eq(Ar, Sr))))
            eqd = lambda a, b: (np.abs(a - b) <= 1e-6 + 1e-5 * np.abs(b))
            for k in range(3):
                if len(Ar) > k + 1:
                    dim_eq[k] += eqd(Ar[:len(Ar) - k], Sr[k:]).sum(axis=0)
                    dim_n[k] += len(Ar) - k
            if len(Ar) > 3:
                prevcopy_frac.append(float(np.mean(eq(Ar[:-1], Sr[1:]))))
                prev2_frac.append(float(np.mean(eq(Ar[:-2], Sr[2:]))))
        agg = aggregate(per, curves, lags, fps)
        lag.update(agg)
        lag["state_equals_action_frac"] = jnum(np.mean(copy_frac), 4)
        lag["state_equals_prev_action_frac"] = jnum(np.mean(prevcopy_frac), 4) if prevcopy_frac else None
        lag["state_equals_action_2back_frac"] = jnum(np.mean(prev2_frac), 4) if prev2_frac else None
        if (lag["state_equals_action_2back_frac"] or 0) > 0.9 and lag["state_equals_action_frac"] <= 0.9 \
                and (lag["state_equals_prev_action_frac"] or 0) <= 0.9:
            lag["state_equals_prev_action_frac"] = lag["state_equals_action_2back_frac"]  # a copy shifted by two frames gets the same flag
        # per-joint copy check: if at least half the joints copy action (shifted 0-2 frames), the lag is not a measurement
        names_used = [sn[x] if sn else x for x in si2]
        frac = dim_eq / np.maximum(dim_n[:, None], 1)
        s_std = np.vstack([e["S_raw"][:, si2] for e in eps]).std(axis=0)
        mov = [j for j in range(len(si2)) if s_std[j] > 0]  # joints that never move cannot be checked for copying
        copy_dims = {k: [names_used[j] for j in mov if frac[k, j] > 0.9] for k in range(3)}
        lag["copied_dims"] = {f"shift{k}": v for k, v in copy_dims.items() if v}
        part = max(range(3), key=lambda k: len(copy_dims[k]))
        if mov and len(copy_dims[part]) >= max(1, 0.5 * len(mov)) and lag["state_equals_action_frac"] <= 0.9 \
                and (lag["state_equals_prev_action_frac"] or 0) <= 0.9:
            lag["status_measured"] = lag.get("status")
            lag["status"] = "undetermined"
            lag["reason"] = f"state copies action (moving joints {len(copy_dims[part])}/{len(mov)}, shifted {part} frames)"
            lag["partial_copy"] = True
        if lag["state_equals_action_frac"] > 0.9 or (lag["state_equals_prev_action_frac"] or 0) > 0.9:
            # a copy, not a measurement: keep the lag numbers but leave it undetermined
            lag["status_measured"] = lag.get("status")
            lag["status"] = "undetermined"
            lag["reason"] = ("state copies action" if lag["state_equals_action_frac"] > 0.9
                             else "state copies action 1-2 frames earlier")
        lag["per_episode"] = [{k: (jnum(v, 3) if isinstance(v, float) else v) for k, v in r.items()} for r in per]
        if agg.get("status") != "ok":
            # guess the cause: does action look like a delta?
            a = np.vstack([e["A"][:, ai2] for e in eps])
            s = np.vstack([e["S"][:, si2] for e in eps])
            ar = np.abs(a).mean(axis=0)
            sr = (s.max(axis=0) - s.min(axis=0)) + 1e-9
            if np.median(ar / sr) < 0.05:
                lag["reason"] = lag.get("reason", "") + "; action looks like a delta"
    res["lag_cmd_state"] = lag
    timing["lag"] = round(time.time() - t1, 1)

    # ---------------- video -> state offset
    vs = {}
    for cam in plan["cam_out"]:
        per, curves, lags = [], [], None
        for e in eps:
            me = e["me"].get(cam)
            if me is None:
                continue
            spd = speed_norm(e["S"])
            r, lags, c = video_lag_episode(me[1:], spd, fps)
            r["ep"] = e["ep"]
            per.append(r)
            if c is not None and r["status"] == "ok":
                curves.append(c)
        if not per:
            vs[cam] = {"status": "undetermined", "reason": "no episode matched to video"}
            continue
        agg = aggregate(per, curves, lags, fps)
        agg["kind"] = plan["cam_meta"][cam]["kind"]
        di = plan["cam_out"][cam].get("decoded_info") or {}
        agg["codec"] = di.get("codec")
        agg["resolution"] = f'{di.get("width")}x{di.get("height")}'
        agg["per_episode"] = [{k: (jnum(v, 3) if isinstance(v, float) else v) for k, v in r.items()} for r in per]
        vs[cam] = agg
    for cam, why in plan["sample"]["skipped_cams"].items():
        vs[cam] = {"status": "skipped", "reason": why, "kind": plan["cam_meta"][cam]["kind"]}
    res["video_sync"] = vs

    # ---------------- anomaly signals
    an_ = {}
    A_all = np.vstack([e["A_raw"] for e in eps])
    S_all = np.vstack([e["S_raw"] for e in eps])
    an_["nan_inf"] = {"action": int((~np.isfinite(A_all)).sum()), "state": int((~np.isfinite(S_all)).sum())}
    # frozen state: runs where every state dim stays the same while the command moves
    R = max(5, int(round(0.3 * fps)))
    frozen_runs, frozen_frames, repeat_frames, total = 0, 0, 0, 0
    run_lengths = Counter()
    frozen_eps = set()
    for e in eps:
        S, A = e["S"], e["A"]
        if len(S) < 3:
            continue
        same = np.all(np.diff(S, axis=0) == 0, axis=1)
        dA = np.abs(np.diff(A, axis=0))
        aspd = (dA / (dA.std(axis=0) + 1e-12)).sum(axis=1)
        thr = np.percentile(aspd, 60) if len(aspd) else 0
        total += len(same)
        repeat_frames += int(same.sum())
        i = 0
        while i < len(same):
            if same[i]:
                j = i
                while j < len(same) and same[j]:
                    j += 1
                L = j - i
                run_lengths[min(L, 10)] += 1
                if L >= R and np.median(aspd[i:j]) > thr and thr > 0:
                    frozen_runs += 1
                    frozen_frames += L
                    frozen_eps.add(e["ep"])
                i = j
            else:
                i += 1
    an_["state_repeat_frac"] = jnum(repeat_frames / max(1, total), 4)
    an_["state_repeat_runlen_hist"] = {str(k): v for k, v in sorted(run_lengths.items())}
    an_["state_frozen_while_commanded"] = {"runs": frozen_runs, "frames": frozen_frames,
                                           "episodes": len(frozen_eps), "min_run_frames": R}
    # dims that never move
    sd = S_all.std(axis=0) if len(S_all) else np.array([])
    pad = lambda names, i: bool(names) and bool(re.search(r"pad|unused|reserved|dummy|placeholder", names[i], re.I))
    dead = [i for i in range(len(sd)) if sd[i] == 0 and not pad(sn, i)]
    an_["state_dims_never_move"] = [(sn[i] if sn else i) for i in dead]
    ad = A_all.std(axis=0) if len(A_all) else np.array([])
    an_["action_dims_never_move"] = [(an[i] if an else i) for i in range(len(ad)) if ad[i] == 0 and not pad(an, i)]
    # spikes: values that jump for one frame and come back
    sp = state_spikes(eps, sn)
    spikes = sp["count"]
    an_["state_spikes"] = spikes
    an_["state_spikes_detail"] = sp
    # compare with metadata stats
    gs = plan.get("global_stats") or {}
    akey, skey = plan["akey"], plan["skey"]
    out_range = {}
    for key, X in ((akey, A_all), (skey, S_all)):
        g = gs.get(key) or {}
        try:
            mn, mx = np.asarray(g["min"], float).reshape(-1), np.asarray(g["max"], float).reshape(-1)
            if len(mn) == X.shape[1]:
                tol = 1e-4 * (np.abs(mx) + np.abs(mn) + 1)
                out_range[key] = int(((X < mn - tol) | (X > mx + tol)).sum())
        except (KeyError, TypeError, ValueError):
            pass
    an_["outside_meta_minmax"] = out_range
    mism, checked, worst = 0, 0, 0.0
    for e in eps:
        sm = plan["stats_meta"].get(e["ep"])
        if not sm:
            continue
        bad = False
        for key, X in ((akey, e["A_raw"]), (skey, e["S_raw"])):
            st = sm.get(key) or {}
            try:
                mmean = np.asarray(st["mean"], float).reshape(-1)
                mmin = np.asarray(st["min"], float).reshape(-1)
                mmax = np.asarray(st["max"], float).reshape(-1)
                mstd = np.asarray(st.get("std", np.ones_like(mmean)), float).reshape(-1)
            except (KeyError, TypeError, ValueError):
                continue
            if len(mmean) != X.shape[1]:
                continue
            checked += 1
            # absolute and relative tolerance, so metadata rounded to 3-4 decimals still matches
            tol_mean = 0.01 * np.abs(mstd) + 1e-3 * np.abs(mmean) + 1e-4
            tol_mm = 1e-3 * np.abs(mmax - mmin) + 1e-3 * np.maximum(np.abs(mmin), np.abs(mmax)) + 1e-4
            r1 = np.abs(X.mean(axis=0) - mmean) / tol_mean
            r2 = np.maximum(np.abs(X.min(axis=0) - mmin), np.abs(X.max(axis=0) - mmax)) / tol_mm
            w = float(max(r1.max(), r2.max()))
            worst = max(worst, w)
            if w > 1:
                bad = True
        mism += int(bad)
    an_["episode_stats_mismatch"] = {"episodes_checked": len([e for e in eps if plan["stats_meta"].get(e["ep"])]),
                                     "episodes_mismatch": mism, "worst_rel": jnum(worst, 4)}
    # video anomalies
    va = {}
    for cam, co in plan["cam_out"].items():
        dup_moving = 0
        rows_checked = 0
        for e in eps:
            me = e["me"].get(cam)
            spd = speed_norm(e["S"])
            if me is None or spd is None:
                continue
            m = me[1:]
            moving = spd > np.percentile(spd, 70)
            rows_checked += int(moving.sum())
            dup_moving += int(((m == 0) & moving).sum())
        va[cam] = {"frames": co["frames"], "dup_frames": co["dup_frames"],
                   "dup_frac": jnum(co["dup_frames"] / max(1, co["frames"]), 4),
                   "dup_while_moving": dup_moving, "moving_rows": rows_checked,
                   "black_frames": co["black_frames"]}
    an_["video"] = va
    # summary flags
    flags = []
    if an_["nan_inf"]["action"] or an_["nan_inf"]["state"]:
        flags.append("NaN/Inf")
    if frozen_runs:
        flags.append("state frozen while commanded")
    if an_["state_dims_never_move"]:
        flags.append("state dims never move")
    if spikes:
        flags.append("one-frame state spikes")
    if sp.get("quat_flips"):
        flags.append("quaternion sign flips")
    if any(v for v in out_range.values()):
        flags.append("values outside meta min/max")
    if mism:
        flags.append("episode stats mismatch")
    for cam, v in va.items():
        if v["dup_while_moving"] >= 3 and v["dup_while_moving"] >= 0.02 * max(1, v["moving_rows"]):
            flags.append(f"repeated video frames while moving ({cam})")
        if v["black_frames"] >= 3:
            flags.append(f"black frames ({cam})")
    for cam, v in vt.items():
        if v["rows_no_frame"]:
            flags.append(f"rows without a video frame ({cam})")
        if v["episodes"] and v["frame_count_equal"] < v["episodes"]:
            flags.append(f"video frames != data rows ({cam})")
    if tm.get("frame_index_gaps"):
        flags.append("frame_index gaps")
    if tm.get("dt", {}).get("dropped_gt_1p5") and not tm.get("synthetic"):
        flags.append("dropped timestamps")
    if tm.get("nonmonotonic"):
        flags.append("timestamp goes backwards or repeats")
    if (lag.get("state_equals_action_frac") and lag["state_equals_action_frac"] > 0.9) or lag.get("partial_copy"):
        flags.append("state copies action")
    if lag.get("state_equals_prev_action_frac") and lag["state_equals_prev_action_frac"] > 0.9:
        flags.append("state copies action 1-2 frames earlier")
    an_["flags"] = flags
    res["anomalies"] = an_
    timing["analyze"] = round(time.time() - t, 1)


def _audit(repo, res, fx, timing):
    plan = load_plan(repo, fx, res, timing)
    analyze(plan, res, timing)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo_id")
    ap.add_argument("--out", default=os.path.join(HERE, "results"))
    ap.add_argument("--cache", default=os.path.join(HERE, "cache"))
    ap.add_argument("--keep", action="store_true", help="keep downloaded files")
    a = ap.parse_args()
    r = audit(a.repo_id, a.out, a.cache, a.keep)
    brief = {"repo": r["repo_id"], "status": r["status"], "error": r.get("error"),
             "lag_ms": (r.get("lag_cmd_state") or {}).get("lag_ms", {}) and r["lag_cmd_state"]["lag_ms"].get("median"),
             "video": {k: (v.get("lag_ms") or {}).get("median") if v.get("status") == "ok" else v.get("status")
                       for k, v in (r.get("video_sync") or {}).items()},
             "synthetic_ts": (r.get("time") or {}).get("synthetic"),
             "flags": (r.get("anomalies") or {}).get("flags"), "t": r["timing_s"]}
    print(json.dumps(brief, ensure_ascii=False))


if __name__ == "__main__":
    main()
