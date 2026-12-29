"""Run the auditor on the same episodes in the LeRobot conversion (cadene/droid_1.0.1) and check that the frame pairing matches the raw MP4 (ME cross-correlation)."""
import json, os, sys, urllib.request
import numpy as np, pyarrow.parquet as pq
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gt_analyze as G, audit
from concurrent.futures import ThreadPoolExecutor
M = json.load(open(sys.argv[1])); data = sys.argv[2]; vdir = sys.argv[3]; os.makedirs(vdir, exist_ok=True)
R = "https://huggingface.co/datasets/cadene/droid_1.0.1/resolve/main/"
KEYS = {"wrist": "observation.images.wrist_left", "ext1": "observation.images.exterior_1_left", "ext2": "observation.images.exterior_2_left"}
def vget(ei, key):
    p = os.path.join(vdir, f"{key}__{ei:06d}.mp4")
    if not os.path.exists(p):
        urllib.request.urlretrieve(R + f"videos/chunk-{ei // 1000:03d}/{key}/episode_{ei:06d}.mp4", p + ".part"); os.rename(p + ".part", p)
    return p
jobs = [(m["lr"]["episode_index"], k) for m in M if m["lr"] and m["lr"]["err"] < 1e-3 for k in KEYS.values()]
with ThreadPoolExecutor(8) as ex: list(ex.map(lambda j: vget(*j), jobs))
F = 1000 / 15
out = []
for m in M:
    lr = m["lr"]
    if not lr or lr["err"] >= 1e-3: continue
    ei = lr["episode_index"]
    meta = json.load(open(os.path.join(data, m["ep"], "meta.json")))
    t = pq.read_table(os.path.join(os.path.dirname(sys.argv[1]), "pq", f"episode_{ei:06d}.parquet"), columns=["observation.state", "timestamp"]).to_pandas()
    S = np.stack(t["observation.state"].values).astype(float); L = len(S)
    row = {"ep": m["ep"], "episode_index": ei, "len": L, "cams": {}}
    for role, key in KEYS.items():
        serial = meta[f"{role}_cam_serial"]
        me_lr, _, wh = G.me_from_mp4(vget(ei, key), L)
        me_raw, _, _ = G.me_from_mp4(os.path.join(data, m["ep"], f"{serial}.mp4"), L)
        n = min(len(me_lr), len(me_raw), L)
        c = {"lr_frames": int(len(me_lr)), "wh": wh}
        if n >= 30:
            # frame pairing: integer offset with the highest correlation between the two MEs (0 = same pairing)
            a, b = me_raw[1:n], me_lr[1:n]
            lags = np.arange(-3, 4)
            cc = audit.xcorr_curve(a, b, lags)
            c["pair_lag"] = int(lags[int(np.nanargmax(cc))]); c["pair_corr"] = float(np.nanmax(cc))
            r = G.est(me_lr[:n], S[:n])[0]
            c["est_lr"] = {k: (float(v) if isinstance(v, (float, np.floating)) else v) for k, v in r.items()}
        row["cams"][role] = c
    out.append(row)
    print(m["ep"], ei, L, " | ".join(f'{k}: pair {v.get("pair_lag")} ({v.get("pair_corr", 0):.2f}) est_lr {v.get("est_lr", {}).get("lag", float("nan")) * F:.1f}' for k, v in row["cams"].items()), flush=True)
json.dump(out, open(sys.argv[4], "w"), indent=1)
