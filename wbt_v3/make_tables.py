#!/usr/bin/env python3
"""results/first and results/last -> lag_by_task.csv, lag_start_vs_end.csv, lag_by_episode.csv"""
import csv
import glob
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
HEAD, WL, WR = ["head_stereo_left", "head_stereo_right"], ["wrist_left"], ["wrist_right"]


def load(part):
    return {d["task"]: d for d in (json.load(open(f)) for f in sorted(glob.glob(f"{HERE}/results/{part}/*.json")))}


def med(d, cams):
    v = [e["lag_ms"] for c in cams for e in d["cameras"][c]["episodes"] if e["status"] == "ok"]
    return (round(float(np.median(v)), 1) if len(v) >= 3 else ""), len(v)


def write(name, rows):
    with open(f"{HERE}/{name}", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)


first, last, rows = load("first"), load("last"), []
for t, d in first.items():
    (h, hn), (l, ln), (r, rn) = med(d, HEAD), med(d, WL), med(d, WR)
    rows.append({"task": t, "end_effector": next(x for x in ("Dex1", "Brainco", "Inspire") if x in t),
                 "head_lag_ms": h, "wrist_left_lag_ms": l, "wrist_right_lag_ms": r,
                 "head_estimates": hn, "wrist_left_estimates": ln, "wrist_right_estimates": rn,
                 "head_right_minus_left_ms": d["head_right_minus_left"].get("ms", ""),
                 "wrist_command_to_state_ms": d["wrist_command_to_state"].get("ms", ""),
                 "timestamp_is_frame_index_over_fps": d["timestamp_is_frame_index_over_fps"]})
write("lag_by_task.csv", rows)
write("lag_start_vs_end.csv", [{"task": t, "total_episodes": d["total_episodes"],
                                **{f"{n}_{p}_ms": med(x, c)[0] for n, c in (("head", HEAD), ("wrist_left", WL), ("wrist_right", WR))
                                   for p, x in (("start", first[t]), ("end", d))}} for t, d in last.items() if t in first])
write("lag_by_episode.csv", [{"task": t, "part": p, "camera": c, **e} for p, D in (("start", first), ("end", last))
                             for t, d in D.items() for c, v in d["cameras"].items() for e in v["episodes"]])
v = [r[k] for r in rows for k in ("head_lag_ms", "wrist_left_lag_ms", "wrist_right_lag_ms") if r[k] != ""]
print(f"{len(rows)} tasks, {len(v)} camera positions, {sum(x > 0 for x in v)} late, median {np.median(v):.1f} ms")
