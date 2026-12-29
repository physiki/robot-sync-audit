"""For each episode in picks.json download trajectory.h5, the metadata json and the mono MP4s."""
import json, os, sys, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
G = "https://storage.googleapis.com/gresearch/"
picks = json.load(open(sys.argv[1])); root = sys.argv[2]
jobs = []
for i, p in enumerate(picks):
    d = os.path.join(root, f"ep{i:02d}"); os.makedirs(d, exist_ok=True)
    pre = p["prefix"]
    jobs.append((pre + "trajectory.h5", os.path.join(d, "trajectory.h5")))
    jobs.append((pre + p["meta"], os.path.join(d, "meta.json")))
    for s in p["mp4"]:
        jobs.append((pre + f"recordings/MP4/{s}.mp4", os.path.join(d, f"{s}.mp4")))
def get(j):
    src, dst = j
    if os.path.exists(dst) and os.path.getsize(dst) > 0: return 0
    url = G + urllib.parse.quote(src, safe="/")
    with urllib.request.urlopen(url, timeout=300) as r, open(dst + ".part", "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b: break
            f.write(b)
    os.rename(dst + ".part", dst); return os.path.getsize(dst)
with ThreadPoolExecutor(6) as ex:
    tot = sum(ex.map(get, jobs))
print("bytes", tot)
