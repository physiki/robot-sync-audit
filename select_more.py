#!/usr/bin/env python3
"""Remove targets that turned out to be simulation after the audit and refill with the next candidates under the same rules and seed order."""
import gzip, json, os, random, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import select_targets as st
HERE = os.path.dirname(os.path.abspath(__file__))
EXCL = {  # confirmed as simulation after the audit (README or robot_type)
    "nurtayev-d/seasondish-shake-ag-1000ep": "README: OmniGibson simulation",
    "elonelonelon/2025-challenge-demos": "copy of BEHAVIOR-1K (simulation) challenge demos",
    "DORLR/VLA_Reach_Spotlight_NewBasicPrompt_v1": "robot_type isaaclab_ur5",
    "otto-95/fr3-isaaclab-pap-v2": "name isaaclab",
    "SteveNguyen/simgen-pilot-p0cam-500-act": "name simgen (looks simulation-generated)",
}
EXTRA_SIM = re.compile(r"isaac|simgen|omnigibson|isaaclab|2025-challenge-demos", re.I)
ts = [json.loads(l) for l in open(os.path.join(HERE, "lists/targets.jsonl"))]
keep = [t for t in ts if t["id"] not in EXCL]
need = {"top": 100 - sum(1 for t in keep if t["group"] == "top"), "random": 100 - sum(1 for t in keep if t["group"] == "random")}
rows = [json.loads(l) for l in gzip.open(os.path.join(HERE, "lists/all_lerobot.jsonl.gz"), "rt", encoding="utf-8")]
rows.sort(key=lambda d: -(d.get("downloads") or 0))
for i, d in enumerate(rows):
    d["rank"] = i + 1
done = {}
for l in open(os.path.join(HERE, "lists/screen.jsonl")):
    o = json.loads(l); done[o["id"]] = o
have = {t["id"] for t in ts}
cache = os.path.join(HERE, "cache/_screen")
out = open(os.path.join(HERE, "lists/screen.jsonl"), "a")
def check(d):
    if d["id"] in done:
        o = done[d["id"]]
    else:
        why = st.prefilter(d)
        o = {"id": d["id"], "ok": False, "why": why, "pre": True} if why else {"id": d["id"], **st.screen(d["id"], cache)}
        o.update({"rank": d["rank"], "downloads": d.get("downloads")})
        done[d["id"]] = o
        out.write(json.dumps(o, ensure_ascii=False) + "\n"); out.flush()
    if o.get("ok") and (EXTRA_SIM.search(d["id"]) or EXTRA_SIM.search(str(o.get("robot_type") or ""))):
        return {**o, "ok": False}
    return o
meta = json.load(open(os.path.join(HERE, "lists/targets_meta.json")))
added = []
last = meta["top_last_rank"]
for d in rows:
    if need["top"] <= 0:
        break
    if d["rank"] <= last or d["id"] in have:
        continue
    o = check(d)
    if o["ok"]:
        added.append({**o, "group": "top", "replacement": True}); need["top"] -= 1; last = d["rank"]
rest = [d for d in rows if d["rank"] > meta["top_last_rank"] and not st.prefilter(d)]
rng = random.Random(st.SEED); rng.shuffle(rest)
tried = 0
for d in rest:
    tried += 1
    if tried <= meta["random_tried"] or d["id"] in have or any(a["id"] == d["id"] for a in added):
        continue
    if need["random"] <= 0:
        break
    o = check(d)
    if o["ok"]:
        added.append({**o, "group": "random", "replacement": True}); need["random"] -= 1
with open(os.path.join(HERE, "lists/targets.jsonl"), "w") as f:
    for t in keep + added:
        f.write(json.dumps(t, ensure_ascii=False) + "\n")
json.dump([{"id": k, "why": v, "group": next((t["group"] for t in ts if t["id"] == k), None)} for k, v in EXCL.items()],
          open(os.path.join(HERE, "lists/excluded_sim.json"), "w"), ensure_ascii=False, indent=1)
meta.update({"replaced_sim": len(EXCL), "top_last_rank_after_replace": last, "random_tried_after_replace": tried - 1})
json.dump(meta, open(os.path.join(HERE, "lists/targets_meta.json"), "w"), ensure_ascii=False, indent=1)
print(json.dumps([(a["id"], a["group"], a.get("robot_type")) for a in added], ensure_ascii=False))
