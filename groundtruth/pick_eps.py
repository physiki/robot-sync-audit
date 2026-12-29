"""Pick episodes from DROID raw 1.0.1 mixing labs and success/failure (list only, fixed seed)."""
import json, random, sys, urllib.parse, urllib.request
B = "https://storage.googleapis.com/storage/v1/b/gresearch/o"
ROOT = "robotics/droid_raw/1.0.1/"
def ls(prefix):
    out, tok = [], None
    while True:
        q = {"prefix": prefix, "delimiter": "/", "fields": "prefixes,items(name,size),nextPageToken"}
        if tok: q["pageToken"] = tok
        d = json.load(urllib.request.urlopen(B + "?" + urllib.parse.urlencode(q), timeout=60))
        out += [("p", p) for p in d.get("prefixes", [])] + [("o", (i["name"], int(i["size"]))) for i in d.get("items", [])]
        tok = d.get("nextPageToken")
        if not tok: return out
rng = random.Random(20261229)
labs = [p for k, p in ls(ROOT) if k == "p"]
picks = []
per_lab = {"success": 2, "failure": 2}
for lab in labs:
    for oc, k in per_lab.items():
        dates = [p for t, p in ls(lab + oc + "/") if t == "p"]
        if not dates: continue
        rng.shuffle(dates)
        got = 0
        for d in dates[:8]:
            eps = [p for t, p in ls(d) if t == "p"]
            if not eps: continue
            ep = rng.choice(eps)
            files = [o for t, o in ls(ep) if t == "o"]
            names = {n.split("/")[-1]: s for n, s in files}
            if "trajectory.h5" not in names: continue
            mp4 = [o for t, o in ls(ep + "recordings/MP4/") if t == "o"]
            mono = {n.split("/")[-1][:-4]: s for n, s in mp4 if n.endswith(".mp4") and "stereo" not in n}
            meta = [n for n in names if n.startswith("metadata")]
            if len(mono) < 2 or not meta: continue
            picks.append({"lab": lab.split("/")[-2], "outcome": oc, "prefix": ep, "h5_size": names["trajectory.h5"],
                          "meta": meta[0], "mp4": mono})
            got += 1
            print(len(picks), lab.split("/")[-2], oc, ep.split("/")[-3:-1], sum(mono.values()) // 1e6, "MB", file=sys.stderr)
            if got >= k: break
json.dump(picks, open(sys.argv[1], "w"), indent=1)
print(len(picks))
