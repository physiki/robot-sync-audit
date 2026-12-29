"""Save the full list of LeRobot-tagged datasets, sorted by downloads (jsonl, gzipped if the name ends in .gz).

Usage: python list_all.py lists/all_lerobot.jsonl.gz
"""
import gzip, json, sys, time
from huggingface_hub import HfApi
out = sys.argv[1]
api = HfApi()
n = 0
t0 = time.time()
with (gzip.open(out, "wt", encoding="utf-8") if out.endswith(".gz") else open(out, "w")) as f:
    for d in api.list_datasets(filter="LeRobot", sort="downloads",
                               expand=["downloads", "gated", "tags", "private", "disabled", "lastModified", "likes"]):
        f.write(json.dumps({"id": d.id, "downloads": d.downloads, "gated": d.gated, "tags": d.tags or [],
                            "private": d.private, "disabled": d.disabled,
                            "lastModified": str(d.last_modified), "likes": d.likes}, ensure_ascii=False) + "\n")
        n += 1
        if n % 5000 == 0:
            print(n, round(time.time() - t0), flush=True)
print("done", n, round(time.time() - t0), flush=True)
