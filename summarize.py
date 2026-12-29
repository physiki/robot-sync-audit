#!/usr/bin/env python3
"""Collect results/*.json into report/summary.csv and report/stats.json.
gen_report.py turns stats.json into the tables of report/summary_en.md; the conclusions are written by hand."""
import csv
import glob
import json
import os
import re
from collections import Counter, defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REP = os.path.join(HERE, "report")

FAMILY = [
    (r"^so[-_]?10[01]|^so_follower|^so10x|^so_arm|^so-arm|^so$", "SO-100/101"),
    (r"koch", "Koch"),
    (r"lekiwi", "LeKiwi"),
    (r"agilex|cobot_magic", "Agilex Cobot Magic (ALOHA-type)"),
    (r"aloha", "ALOHA"),
    (r"franka|panda|fr3", "Franka"),
    (r"widowx|wx250|bridge", "WidowX"),
    (r"google_robot|fractal|rt-?1", "Google Robot"),
    (r"xarm", "xArm"),
    (r"ur5|ur10|ur3|^ur", "UR"),
    (r"yam", "YAM"),
    (r"piper", "PiPER"),
    (r"unitree|g1|h1", "Unitree"),
    (r"galbot", "Galbot"),
    (r"alphabot|ai2_", "AI2 Alphabot"),
    (r"kuavo|leju", "Leju Kuavo"),
    (r"kuka|iiwa", "KUKA"),
    (r"airbot", "Airbot"),
    (r"a2d|agibot", "AgiBot"),
    (r"openarm", "OpenArm"),
    (r"stretch", "Stretch"),
    (r"sawyer", "Sawyer"),
]


def family(rt, repo=""):
    s = (rt or "").lower()
    if not s or s in ("unknown", "none", "null"):
        s2 = repo.lower()
        for pat, name in FAMILY:
            if re.search(pat, s2.split("/")[-1]):
                return name + " (guessed from name)"
        return "Unknown"
    for pat, name in FAMILY:
        if re.search(pat, s):
            return name
    return "Other"


def q(v, nd=1):
    v = np.asarray([x for x in v if x is not None and np.isfinite(x)], float)
    if not len(v):
        return None
    p = np.percentile(v, [10, 25, 50, 75, 90])
    return {"n": len(v), "p10": round(p[0], nd), "p25": round(p[1], nd), "median": round(p[2], nd),
            "p75": round(p[3], nd), "p90": round(p[4], nd), "min": round(v.min(), nd), "max": round(v.max(), nd)}


def fmt_q(d, unit="ms"):
    if not d:
        return "-"
    return f"median {d['median']}{unit} (IQR {d['p25']}..{d['p75']}, 10-90% {d['p10']}..{d['p90']}, n={d['n']})"


def pct(a, b):
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else f"{a}/0"


def reason_key(r):
    if not r:
        return "?"
    if "suspected copy" in r:
        return "suspected copy (integer lag, corr ~1)"
    if "copies action" in r:
        return "state copies action (shifted 0-2 frames)"
    if "different spaces" in r:
        return "action/state in different spaces (joint vs Cartesian)"
    if "names and dims do not match" in r or "dims differ" in r:
        return "action/state dims or names do not match"
    if "delta" in r:
        return "action is a delta"
    m = re.search(r"main reason: (.+)$", r)
    if m:
        return m.group(1).split(";")[0].strip()
    if "determined episodes" in r:
        return "only 1-2 episodes (fewer than 3)"
    return r[:40]


def main():
    files = sorted(glob.glob(os.path.join(HERE, "results/*.json")))
    rs = [json.load(open(f)) for f in files]
    tgt = {}
    tp = os.path.join(HERE, "lists/targets.jsonl")
    if os.path.exists(tp):
        for l in open(tp):
            o = json.loads(l)
            tgt[o["id"]] = o
    rs = [r for r in rs if r.get("repo_id") in tgt] if tgt else rs
    ok = [r for r in rs if r.get("status") == "ok"]
    failed = [r for r in rs if r.get("status") != "ok"]
    rows = []
    for r in rs:
        t = tgt.get(r["repo_id"], {})
        m = r.get("meta") or {}
        tm = r.get("time") or {}
        lag = r.get("lag_cmd_state") or {}
        an = r.get("anomalies") or {}
        rd = m.get("readme") or {}
        # suspected copy: correlation ~1, or the lag sits on an integer frame with almost no spread across episodes (a real measurement scatters)
        lf = lag.get("lag_frames") or {}
        if lag.get("status") == "ok" and lf:
            med = lf.get("median") or 0
            iqr = (lf.get("p75") or 0) - (lf.get("p25") or 0)
            cm = (lag.get("corr") or {}).get("median") or 0
            if cm >= 0.995 or (abs(med - round(med)) < 0.05 and iqr < 0.04 and round(med) <= 2):
                lag = dict(lag)
                lag["status"] = "undetermined"
                lag["reason"] = f"suspected copy (integer lag {med} frames, IQR {round(iqr, 3)}, corr {cm})"
                lag["suspect_copy"] = True
        row = {"repo_id": r["repo_id"], "group": t.get("group"), "rank": t.get("rank"), "downloads": t.get("downloads"),
               "status": r.get("status"), "error": (r.get("error") or "")[:200],
               "version": m.get("codebase_version"), "robot_type": m.get("robot_type"),
               "family": family(m.get("robot_type"), r["repo_id"]), "fps": m.get("fps"),
               "n_cameras": m.get("n_cameras"), "total_episodes": m.get("total_episodes"),
               "total_frames": m.get("total_frames"),
               "sample_episodes": (r.get("sample") or {}).get("episodes"),
               "sample_frames": (r.get("sample") or {}).get("frames"),
               "license": (r.get("hub") or {}).get("license"),
               "units_in_names": m.get("units_in_names"), "frame_in_names": m.get("frame_in_names"),
               "readme_units": rd.get("units"), "readme_frame": rd.get("frame"), "readme_template_only": rd.get("template_only"),
               "calibration_declared": m.get("calibration_declared"),
               "calibration_files": len(m.get("calibration_files") or []),
               "action_kind": m.get("action_kind"), "state_kind": m.get("state_kind"),
               "ts_synthetic": tm.get("synthetic"), "ts_class": tm.get("ts_class"),
               "ts_max_dev_s": tm.get("max_dev_from_index_over_fps_s"),
               "dt_on_grid": tm.get("dt_on_fps_grid_frac"),
               "dt_std_ms": (tm.get("dt") or {}).get("std_ms"), "dt_dropped": (tm.get("dt") or {}).get("dropped_gt_1p5"),
               "dt_dup": (tm.get("dt") or {}).get("dup_lt_0p5"),
               "fps_mismatch": tm.get("fps_mismatch"),
               "cmd_status": lag.get("status"), "cmd_match": lag.get("match"),
               "cmd_lag_ms": (lag.get("lag_ms") or {}).get("median"),
               "cmd_lag_ms_p25": (lag.get("lag_ms") or {}).get("p25"), "cmd_lag_ms_p75": (lag.get("lag_ms") or {}).get("p75"),
               "cmd_lag_frames": (lag.get("lag_frames") or {}).get("median"),
               "cmd_corr": (lag.get("corr") or {}).get("median"),
               "cmd_ok_eps": f'{lag.get("n_ok")}/{lag.get("n_episodes")}' if lag.get("n_episodes") is not None else None,
               "cmd_reason": lag.get("reason"), "cmd_suspect_copy": bool(lag.get("suspect_copy")),
               "cmd_lag_frames_iqr": round(((lag.get("lag_frames") or {}).get("p75") or 0) - ((lag.get("lag_frames") or {}).get("p25") or 0), 3) if lag.get("lag_frames") else None,
               "state_eq_action": lag.get("state_equals_action_frac"),
               "state_eq_prev_action": lag.get("state_equals_prev_action_frac"),
               "state_repeat_frac": an.get("state_repeat_frac"),
               "frozen_runs": (an.get("state_frozen_while_commanded") or {}).get("runs"),
               "spikes": an.get("state_spikes"),
               "flags": "; ".join(an.get("flags") or []),
               }
        vs = r.get("video_sync") or {}
        for i, (cam, v) in enumerate(list(vs.items())[:2], 1):
            row[f"cam{i}"] = cam
            row[f"cam{i}_kind"] = v.get("kind")
            row[f"cam{i}_codec"] = v.get("codec")
            row[f"cam{i}_status"] = v.get("status")
            row[f"cam{i}_lag_ms"] = (v.get("lag_ms") or {}).get("median")
            row[f"cam{i}_lag_frames"] = (v.get("lag_frames") or {}).get("median")
            row[f"cam{i}_corr"] = (v.get("corr") or {}).get("median")
            row[f"cam{i}_reason"] = v.get("reason")
        rows.append(row)
    keys = []
    for row in rows:
        for k in row:
            if k not in keys:
                keys.append(k)
    os.makedirs(REP, exist_ok=True)
    with open(os.path.join(REP, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for row in sorted(rows, key=lambda x: (x["group"] or "", x["rank"] or 0)):
            w.writerow(row)

    S = {"n_results": len(rs), "n_ok": len(ok), "n_failed": len(failed),
         "by_group": dict(Counter(tgt.get(r["repo_id"], {}).get("group") for r in ok))}
    S["fail_reasons"] = dict(Counter(re.sub(r"\s+", " ", (r.get("error") or "?"))[:80] for r in failed).most_common(20))
    okrows = [x for x in rows if x["status"] == "ok"]

    # time axis
    tsk = [x for x in okrows if x["ts_synthetic"] is not None]
    syn = [x for x in tsk if x["ts_synthetic"]]
    S["timestamp"] = {"with_ts": len(tsk), "synthetic": len(syn),
                      "class": dict(Counter(x["ts_class"] or ("computed" if x["ts_synthetic"] else "?") for x in tsk)),
                      "real": [{"repo": x["repo_id"], "fps": x["fps"], "class": x["ts_class"], "on_grid": x["dt_on_grid"],
                                "dt_std_ms": x["dt_std_ms"], "dropped": x["dt_dropped"],
                                "dup": x["dt_dup"], "max_dev_s": x["ts_max_dev_s"], "family": x["family"]}
                               for x in tsk if not x["ts_synthetic"]]}
    vt_const, vt_n = 0, 0
    fc_mis, fc_n, nofr = 0, 0, 0
    for r in ok:
        for cam, v in ((r.get("time") or {}).get("video") or {}).items():
            if not v.get("episodes"):
                continue
            vt_n += 1
            vt_const += int(bool(v.get("pts_constant")))
            fc_n += 1
            fc_mis += int(v.get("frame_count_equal", 0) < v.get("episodes", 0))
            nofr += int(v.get("rows_no_frame", 0) > 0)
    S["video_time"] = {"cams": vt_n, "pts_constant": vt_const, "frame_count_mismatch_cams": fc_mis,
                       "rows_without_frame_cams": nofr}

    # command -> state
    cmd_ok = [x for x in okrows if x["cmd_status"] == "ok"]
    S["cmd"] = {"n": len(okrows), "ok": len(cmd_ok), "all": q([x["cmd_lag_ms"] for x in cmd_ok]),
                "frames": q([x["cmd_lag_frames"] for x in cmd_ok], 2)}
    fam = defaultdict(list)
    for x in cmd_ok:
        fam[x["family"]].append(x["cmd_lag_ms"])
    S["cmd"]["by_family"] = {k: q(v) for k, v in sorted(fam.items(), key=lambda kv: -len(kv[1]))}
    S["cmd"]["by_action_kind"] = {k: q([x["cmd_lag_ms"] for x in cmd_ok if x["action_kind"] == k])
                                  for k in ("joint", "cartesian", "mixed")}
    S["cmd"]["corr_ge_0p5"] = q([x["cmd_lag_ms"] for x in cmd_ok if (x["cmd_corr"] or 0) >= 0.5])
    S["cmd"]["corr_lt_0p5"] = q([x["cmd_lag_ms"] for x in cmd_ok if (x["cmd_corr"] or 0) < 0.5])
    S["cmd"]["frames_by_fps"] = {str(f): q([x["cmd_lag_frames"] for x in cmd_ok if x["fps"] == f], 2)
                                 for f in sorted({x["fps"] for x in cmd_ok if x["fps"]})}
    S["cmd"]["undetermined_reasons"] = dict(Counter(reason_key(x["cmd_reason"]) for x in okrows
                                                    if x["cmd_status"] != "ok").most_common())
    S["cmd"]["state_eq_action"] = [x["repo_id"] for x in okrows if (x["state_eq_action"] or 0) > 0.9]
    S["cmd"]["copy_any"] = [x["repo_id"] for x in okrows if any(w in (x["cmd_reason"] or "") for w in ("copies action", "suspected copy"))]
    S["cmd"]["suspect_copy"] = [x["repo_id"] for x in okrows if x.get("cmd_suspect_copy")]
    S["cmd"]["state_eq_prev_action"] = [x["repo_id"] for x in okrows if (x["state_eq_prev_action"] or 0) > 0.9]
    S["cmd"]["gt_200ms"] = sorted([(x["repo_id"], x["cmd_lag_ms"], x["family"]) for x in cmd_ok if x["cmd_lag_ms"] > 200],
                                  key=lambda t: -t[1])[:15]
    S["cmd"]["le_0ms"] = sorted([(x["repo_id"], x["cmd_lag_ms"], x["family"]) for x in cmd_ok if x["cmd_lag_ms"] <= 0],
                                key=lambda t: t[1])[:15]

    # video -> state
    cams = []
    for r in ok:
        fps = (r.get("meta") or {}).get("fps") or 0
        for cam, v in (r.get("video_sync") or {}).items():
            cams.append({"repo": r["repo_id"], "cam": cam, "kind": v.get("kind"), "codec": v.get("codec"),
                         "status": v.get("status"), "reason": v.get("reason"), "fps": fps,
                         "lag_ms": (v.get("lag_ms") or {}).get("median"),
                         "lag_frames": (v.get("lag_frames") or {}).get("median"),
                         "iqr_frames": ((v.get("lag_frames") or {}).get("p75") or 0) - ((v.get("lag_frames") or {}).get("p25") or 0)
                         if v.get("lag_frames") else None,
                         "corr": (v.get("corr") or {}).get("median"),
                         "family": family((r.get("meta") or {}).get("robot_type"), r["repo_id"])})
    vok = [c for c in cams if c["status"] == "ok"]
    S["video"] = {"cams": len(cams), "ok": len(vok), "skipped": sum(1 for c in cams if c["status"] == "skipped"),
                  "all_ms": q([c["lag_ms"] for c in vok]), "all_frames": q([c["lag_frames"] for c in vok], 2),
                  "abs_gt_half_frame": sum(1 for c in vok if abs(c["lag_frames"]) > 0.5),
                  "abs_gt_1_frame": sum(1 for c in vok if abs(c["lag_frames"]) > 1),
                  "abs_gt_2_frame": sum(1 for c in vok if abs(c["lag_frames"]) > 2),
                  "abs_gt_50ms": sum(1 for c in vok if abs(c["lag_ms"]) > 50),
                  "abs_gt_100ms": sum(1 for c in vok if abs(c["lag_ms"]) > 100)}
    S["video"]["by_kind"] = {k: q([c["lag_ms"] for c in vok if c["kind"] == k]) for k in ("fixed", "wrist")}
    S["video"]["by_kind_frames"] = {k: q([c["lag_frames"] for c in vok if c["kind"] == k], 2) for k in ("fixed", "wrist")}
    S["video"]["ok_by_kind"] = {k: pct(sum(1 for c in vok if c["kind"] == k),
                                       sum(1 for c in cams if c["kind"] == k and c["status"] != "skipped"))
                                for k in ("fixed", "wrist")}
    S["video"]["by_codec"] = {k: q([c["lag_ms"] for c in vok if c["codec"] == k])
                              for k in sorted({c["codec"] for c in vok if c["codec"]})}
    fam = defaultdict(list)
    for c in vok:
        fam[c["family"]].append(c["lag_ms"])
    S["video"]["by_family"] = {k: q(v) for k, v in sorted(fam.items(), key=lambda kv: -len(kv[1]))}
    S["video"]["undetermined_reasons"] = dict(Counter(reason_key(c["reason"]) for c in cams
                                                      if c["status"] == "undetermined").most_common())
    S["video"]["skip_reasons"] = dict(Counter((c["reason"] or "")[:30] for c in cams if c["status"] == "skipped").most_common())
    S["video"]["largest"] = sorted([(c["repo"], c["cam"], c["lag_ms"], c["lag_frames"], c["corr"], c["kind"])
                                    for c in vok], key=lambda t: -abs(t[2]))[:15]
    # difference between two cameras in the same dataset
    per_repo = defaultdict(list)
    for c in vok:
        per_repo[c["repo"]].append(c)
    diffs = [(k, round(abs(v[0]["lag_ms"] - v[1]["lag_ms"]), 1), v[0]["cam"], v[0]["lag_ms"], v[1]["cam"], v[1]["lag_ms"])
             for k, v in per_repo.items() if len(v) >= 2]
    S["video"]["cam_pair_diff_ms"] = q([d[1] for d in diffs])
    S["video"]["cam_pair_diff_top"] = sorted(diffs, key=lambda d: -d[1])[:10]

    # anomaly signals
    flagged = [x for x in okrows if x["flags"]]
    fc = Counter()
    ex = defaultdict(list)
    for x in okrows:
        for f in [f.strip() for f in (x["flags"] or "").split(";") if f.strip()]:
            base = re.sub(r"\s*\(.*\)$", "", f)
            if x["repo_id"] not in ex[base]:
                fc[base] += 1
                ex[base].append(x["repo_id"])
    S["anomalies"] = {"n": len(okrows), "any_flag": len(flagged), "by_flag": dict(fc.most_common()),
                      "examples": {k: v[:6] for k, v in ex.items()}}
    S["anomalies"]["state_repeat_frac"] = q([x["state_repeat_frac"] for x in okrows], 3)
    S["anomalies"]["state_repeat_gt_30pct"] = sorted([(x["repo_id"], x["state_repeat_frac"]) for x in okrows
                                                      if (x["state_repeat_frac"] or 0) > 0.3], key=lambda t: -t[1])[:15]

    # spike details, repeated-frame ratio, comparison of conversions of the same source
    sp_list = []
    dup_list = []
    conv = []
    for r in ok:
        an = r.get("anomalies") or {}
        d = an.get("state_spikes_detail") or {}
        if d.get("count") or d.get("quat_flips"):
            ex = d.get("examples") or {}
            sp_list.append({"repo": r["repo_id"], "count": d.get("count"), "quat_flips": d.get("quat_flips"),
                            "by_dim": d.get("by_dim"),
                            "example": next(iter(ex.items()), None)})
        for cam, v in (an.get("video") or {}).items():
            if v.get("moving_rows"):
                dup_list.append({"repo": r["repo_id"], "cam": cam.replace("observation.images.", ""),
                                 "ratio": round(v["dup_while_moving"] / v["moving_rows"], 4),
                                 "dup_frac_all": v.get("dup_frac"), "black": v.get("black_frames")})
        if re.search(r"droid|bridge", r["repo_id"], re.I):
            m = r.get("meta") or {}
            lag = r.get("lag_cmd_state") or {}
            conv.append({"repo": r["repo_id"], "version": m.get("codebase_version"), "fps": m.get("fps"),
                         "action": (m.get("action_names") or [])[:8], "state": (m.get("state_names") or [])[:8],
                         "cmd_status": lag.get("status"), "cmd_ms": (lag.get("lag_ms") or {}).get("median"),
                         "cmd_corr": (lag.get("corr") or {}).get("median"), "cmd_reason": lag.get("reason"),
                         "video": {c.replace("observation.images.", ""): ((v.get("lag_ms") or {}).get("median") if v.get("status") == "ok" else v.get("status"))
                                   for c, v in (r.get("video_sync") or {}).items()}})
    S["spikes"] = sorted(sp_list, key=lambda x: -(x["count"] or 0) - 100 * (x["quat_flips"] or 0))
    S["dup_ratio"] = sorted(dup_list, key=lambda x: -x["ratio"])
    S["dup_ratio_q"] = q([x["ratio"] * 100 for x in dup_list], 2)
    S["dup_ratio_ge_2pct"] = sum(1 for x in dup_list if x["ratio"] >= 0.02)
    S["dup_ratio_ge_10pct"] = sum(1 for x in dup_list if x["ratio"] >= 0.10)
    S["dup_cams"] = len(dup_list)
    S["conversions"] = sorted(conv, key=lambda x: x["repo"])

    # labelling
    n = len(okrows)
    S["notation"] = {"n": n,
                     "units_in_names": sum(1 for x in okrows if x["units_in_names"]),
                     "frame_in_names": sum(1 for x in okrows if x["frame_in_names"]),
                     "readme_units": sum(1 for x in okrows if x["readme_units"]),
                     "readme_frame": sum(1 for x in okrows if x["readme_frame"]),
                     "units_any": sum(1 for x in okrows if x["units_in_names"] or x["readme_units"]),
                     "frame_any": sum(1 for x in okrows if x["frame_in_names"] or x["readme_frame"]),
                     "calibration": sum(1 for x in okrows if x["calibration_declared"]),
                     "calibration_files": sum(1 for x in okrows if x["calibration_files"]),
                     "readme_template_only": sum(1 for x in okrows if x["readme_template_only"]),
                     "license": dict(Counter((x["license"] or "none") for x in okrows).most_common(8))}
    S["meta_mix"] = {"version": dict(Counter(x["version"] for x in okrows)),
                     "family": dict(Counter(x["family"] for x in okrows).most_common()),
                     "fps": dict(Counter(x["fps"] for x in okrows).most_common())}
    # group comparison
    S["group_compare"] = {}
    for g in ("top", "random"):
        gr = [x for x in okrows if x["group"] == g]
        S["group_compare"][g] = {"n": len(gr),
                                 "synthetic": sum(1 for x in gr if x["ts_synthetic"]),
                                 "cmd_ok": sum(1 for x in gr if x["cmd_status"] == "ok"),
                                 "cmd_ms": q([x["cmd_lag_ms"] for x in gr if x["cmd_status"] == "ok"]),
                                 "flagged": sum(1 for x in gr if x["flags"]),
                                 "units_any": sum(1 for x in gr if x["units_in_names"] or x["readme_units"]),
                                 "calibration": sum(1 for x in gr if x["calibration_declared"])}
    vp = os.path.join(REP, "validation.json")
    S["validation"] = json.load(open(vp)) if os.path.exists(vp) else None
    json.dump(S, open(os.path.join(REP, "stats.json"), "w"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: S[k] for k in ("n_results", "n_ok", "n_failed", "by_group")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
