"""Download candidate LeRobot episode parquets, match them to the h5 joint values to pick the true pair, and measure the row shift (offset)."""
import json, os, sys, urllib.request
import numpy as np, h5py, pyarrow.parquet as pq
from concurrent.futures import ThreadPoolExecutor
M = json.load(open(sys.argv[1])); data = sys.argv[2]; out_dir = sys.argv[3]
os.makedirs(out_dir, exist_ok=True)
R = "https://huggingface.co/datasets/cadene/droid_1.0.1/resolve/main/"
def pget(ei):
    p = os.path.join(out_dir, f"episode_{ei:06d}.parquet")
    if not os.path.exists(p):
        u = R + f"data/chunk-{ei // 1000:03d}/episode_{ei:06d}.parquet"
        urllib.request.urlretrieve(u, p + ".part"); os.rename(p + ".part", p)
    return p
jobs = sorted({c["episode_index"] for m in M for c in m["len_cands"]})
with ThreadPoolExecutor(8) as ex: list(ex.map(pget, jobs))
res = []
for m in M:
    with h5py.File(os.path.join(data, m["ep"], "trajectory.h5")) as f:
        J = f["observation/robot_state/joint_positions"][:]
    best = None
    for c in m["len_cands"]:
        t = pq.read_table(pget(c["episode_index"]), columns=["observation.state", "date", "collector_id", "building"]).to_pandas()
        S = np.stack(t["observation.state"].values)[:, :7]
        L = len(S)
        for off in range(0, len(J) - L + 1):
            err = np.abs(S - J[off:off + L]).max()
            if best is None or err < best["err"]:
                best = {"episode_index": c["episode_index"], "offset": off, "err": float(err), "len": L,
                        "date": str(t["date"].iloc[0]), "collector_id": str(t["collector_id"].iloc[0])}
    ok = best is not None and best["err"] < 1e-3 and best["date"] == m["date"] and best["collector_id"] == m["user_id"]
    m["lr"] = best; m["lr_ok"] = bool(ok)
    res.append(m)
    print(m["ep"], m["n_steps"], best and (best["episode_index"], best["len"], best["offset"], round(best["err"], 6), best["date"], best["collector_id"]), "OK" if ok else "--")
json.dump(res, open(sys.argv[1], "w"), indent=1)
print("matched", sum(m["lr_ok"] for m in res), "/", len(res))
