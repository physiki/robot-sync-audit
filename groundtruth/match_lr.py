"""Stream cadene/droid_1.0.1 episodes_stats.jsonl and find episodes whose camera extrinsics (first ext1, ext2, wrist values) and length match the raw episodes."""
import json, os, sys, urllib.request
import numpy as np
import h5py
root = sys.argv[1]
eps = []
for d in sorted(os.listdir(root)):
    p = os.path.join(root, d)
    if not d.startswith("ep") or not os.path.isdir(p): continue
    m = json.load(open(os.path.join(p, "meta.json")))
    with h5py.File(os.path.join(p, "trajectory.h5")) as f:
        n = len(f["observation/timestamp/control/step_start"])
    eps.append({"ep": d, "uuid": m["uuid"], "n": n, "ext1": np.array(m["ext1_cam_extrinsics"]), "ext2": np.array(m["ext2_cam_extrinsics"]), "date": m["date"], "user_id": m["user_id"]})
url = "https://huggingface.co/datasets/cadene/droid_1.0.1/resolve/main/meta/episodes_stats.jsonl"
cands = {e["ep"]: [] for e in eps}
with urllib.request.urlopen(url, timeout=600) as r:
    for i, line in enumerate(r):
        s = json.loads(line)
        st = s["stats"]
        try:
            e1 = np.array(st["camera_extrinsics.exterior_1_left"]["mean"], float)
            e2 = np.array(st["camera_extrinsics.exterior_2_left"]["mean"], float)
        except KeyError:
            continue
        for e in eps:
            if np.abs(e1 - e["ext1"]).max() < 2e-3 and np.abs(e2 - e["ext2"]).max() < 2e-3:
                L = int(st["timestamp"]["count"][0]) if "timestamp" in st else None
                cands[e["ep"]].append({"episode_index": s["episode_index"], "length": L})
        if i % 20000 == 0: print("line", i, file=sys.stderr, flush=True)
out = []
for e in eps:
    out.append({"ep": e["ep"], "uuid": e["uuid"], "n_steps": e["n"], "date": e["date"], "user_id": e["user_id"], "cands": cands[e["ep"]]})
    print(e["ep"], e["n"], [(c["episode_index"], c["length"]) for c in cands[e["ep"]]][:8], len(cands[e["ep"]]))
json.dump(out, open(sys.argv[2], "w"), indent=1)
