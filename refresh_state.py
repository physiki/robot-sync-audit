#!/usr/bin/env python3
"""Recompute only the state-spike check, with the new rule, for results measured before 02:46 (video is not downloaded again).
Re-downloads the data files of the same sample (same episodes), replaces state_spikes and fixes the flags.
(One-off maintenance script used during the 2026-12-29 run; kept so the history of the results is reproducible.)

Usage: python refresh_state.py --before "2026-12-29T02:46:22" [--jobs 3]
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def one(path):
    import audit
    r = json.load(open(path))
    repo = r["repo_id"]
    audit.decode_motion = lambda *a, **k: ({"codec": None, "width": 0, "height": 0, "truncated": False},
                                           np.array([]), np.array([]), np.array([]))
    fx = audit.Fetcher(repo, os.path.join(HERE, "cache", "refresh__" + repo.replace("/", "__")))
    try:
        plan = audit.load_plan(repo, fx, {}, {})
    finally:
        shutil.rmtree(fx.cache, ignore_errors=True)
    sp = audit.state_spikes(plan["episodes"], plan["sn"])
    an = r["anomalies"]
    an["state_spikes"] = sp["count"]
    an["state_spikes_detail"] = sp
    flags = [f for f in an.get("flags", []) if f != "one-frame state spikes" and not f.startswith("repeated video frames while moving")]
    if sp["count"]:
        flags.append("one-frame state spikes")
    if sp.get("quat_flips"):
        flags.append("quaternion sign flips")
    for cam, v in (an.get("video") or {}).items():
        if v["dup_while_moving"] >= 3 and v["dup_while_moving"] >= 0.02 * max(1, v["moving_rows"]):
            flags.append(f"repeated video frames while moving ({cam})")
    an["flags"] = flags
    r["refreshed_state_spikes"] = True
    tmp = path + ".tmp"
    json.dump(r, open(tmp, "w"), ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return repo, sp["count"], sp.get("quat_flips")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", default="")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--one")
    ap.add_argument("--rule", default="v3")
    a = ap.parse_args()
    if a.one:
        print(json.dumps(one(a.one), ensure_ascii=False), flush=True)
        return
    todo = []
    for f in sorted(glob.glob(os.path.join(HERE, "results/*.json"))):
        try:
            r = json.load(open(f))
        except Exception:
            continue
        t = r.get("audited_at", "")[:19]
        rule = ((r.get("anomalies") or {}).get("state_spikes_detail") or {}).get("rule")
        cnt = (r.get("anomalies") or {}).get("state_spikes") or 0
        if r.get("status") == "ok" and a.after <= t < a.before and rule != a.rule and cnt > 0:
            todo.append(f)
    print("refresh", len(todo), flush=True)
    from concurrent.futures import ThreadPoolExecutor

    def run(f):
        p = subprocess.run(["nice", "-n", "19", sys.executable, "-I", os.path.abspath(__file__), "--before", a.before,
                            "--one", f], capture_output=True, text=True, timeout=1200)
        return (p.stdout.strip().splitlines() or [p.stderr.strip()[-300:]])[-1]
    with ThreadPoolExecutor(a.jobs) as ex:
        for out in ex.map(run, todo):
            print(out, flush=True)


if __name__ == "__main__":
    main()
