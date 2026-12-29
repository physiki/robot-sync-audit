#!/usr/bin/env python3
"""report/stats.json → report/parts/body.md (tables and numbers), then
report/summary_en.md = parts/head.md + body.md + tail.md + appendix.md (head, tail and appendix are written by hand)."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REP = os.path.join(HERE, "report")


def pct(a, b):
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else "0/0"


def qrow(name, d, unit="ms"):
    if not d:
        return f"| {name} | 0 | - | - | - |"
    return (f"| {name} | {d['n']} | {d['median']} | {d['p25']} ~ {d['p75']} | {d['p10']} ~ {d['p90']} |")


def main():
    S = json.load(open(os.path.join(REP, "stats.json")))
    tm = json.load(open(os.path.join(HERE, "lists/targets_meta.json")))
    L = []
    a = L.append
    n_ok = S["n_ok"]
    a("## What was measured\n")
    a(f"- Population: {tm['n_all']:,} Hugging Face datasets tagged `LeRobot` (list taken 2026-12-29 01:5x KST).")
    a(f"- Selection: not gated; simulation and first-person human video excluded by name, tags and robot_type; `meta/info.json` has action, observation.state and video; format v2.x or v3.0.")
    a(f"  - Top 100 by downloads: ranks 1 to {tm['top_last_rank']} scanned, the 100 that qualified.")
    a(f"  - Random 100: the remaining {tm['rest_prefiltered']:,} (after name/tag filtering) shuffled with seed {tm['seed']}; {tm['random_tried']} opened, the 100 that qualified.")
    if tm.get("replaced_sim"):
        a(f"  - {tm['replaced_sim']} datasets that turned out to be simulation after the audit (README or robot_type; `lists/excluded_sim.json`: OmniGibson, a BEHAVIOR-1K copy, Isaac Lab, ...) were removed and replaced by the next candidates under the same rules and seed order (top list scanned to rank {tm.get('top_last_rank_after_replace')}).")
    a(f"  - Lists: `lists/targets.jsonl`, screening log `lists/screen.jsonl`.")
    a(f"- Result: {S['n_results']} audited, {n_ok} measured to the end (top {S['by_group'].get('top', 0)}, random {S['by_group'].get('random', 0)}), {S['n_failed']} failed.")
    if S["fail_reasons"]:
        def fr(k):
            if "Invalid data" in k:
                return "video decode error (broken packet)"
            if "meta/episodes" in k:
                return "v3.0 but no meta/episodes files"
            if "404" in k:
                return "data parquet referenced by info.json missing (404, lance-format repo)"
            return k[:60]
        a("  - Failure reasons (each is a defect in the data itself): " + "; ".join(f"{fr(k)} ×{v}" for k, v in S["fail_reasons"].items()))
    mm = S["meta_mix"]
    a(f"- Format: " + ", ".join(f"{k} {v}" for k, v in mm["version"].items()) +
      f". fps: " + ", ".join(f"{k}→{v}" for k, v in list(mm["fps"].items())[:8]) + ".")
    a(f"- Robot family: " + ", ".join(f"{k} {v}" for k, v in mm["family"].items()) + ".")
    a("- Sample: v3.0 up to the first 50 episodes of the first data file, v2.x 24 episodes spread over the whole set. Up to 2 cameras (one fixed + one wrist preferred), at most 500 MB of video and 15,000 frames per camera.\n")

    t = S["timestamp"]
    a("## 1. Are timestamps real capture times?\n")
    a(f"- Of {t['with_ts']} datasets with a timestamp column, **{pct(t['synthetic'], t['with_ts'])} are computed as `frame_index / fps`** (difference under 0.5 ms).")
    a("- Classes: " + ", ".join(f"{k} {v}" for k, v in t["class"].items()) + ".")
    if t["real"]:
        a("- Not computed:")
        a("\n| Dataset | fps | Class | Share of intervals on grid | dt std ms | Intervals > 1.5/fps |")
        a("|---|---|---|---|---|---|")
        for x in t["real"]:
            a(f"| {x['repo']} | {x['fps']} | {x.get('class')} | {x.get('on_grid')} | {x['dt_std_ms']} | {x['dropped']} |")
    vt = S["video_time"]
    a(f"\n- Video pts intervals: {pct(vt['pts_constant'], vt['cams'])} of {vt['cams']} measured cameras have constant intervals (std under 0.1 ms). The video times are also stamped from fps at encoding, so they carry no real shutter time.")
    a(f"- Video frames in the episode window != data rows: {pct(vt['frame_count_mismatch_cams'], vt['cams'])} cameras; cameras with rows that have no frame at their timestamp (+-0.5/fps): {vt['rows_without_frame_cams']}.\n")

    c = S["cmd"]
    a("## 2. Command (action) → state (observation.state) lag\n")
    a(f"- Datasets determined: {pct(c['ok'], c['n'])}. Each dataset contributes the median over its episodes; the table shows the distribution of those medians.\n")
    a("| Group | Datasets | Median ms | IQR ms | 10-90% ms |")
    a("|---|---|---|---|---|")
    a(qrow("All", c["all"]))
    a(qrow("corr >= 0.5 (reliable)", c.get("corr_ge_0p5")))
    a(qrow("corr 0.3-0.5 (weak)", c.get("corr_lt_0p5")))
    for k, v in (c.get("by_action_kind") or {}).items():
        if v:
            a(qrow(f"action is {k}", v))
    a("\n#### By robot family\n")
    a("| Family | Datasets | Median ms | IQR ms | 10-90% ms |")
    a("|---|---|---|---|---|")
    for k, v in c["by_family"].items():
        a(qrow(k, v))
    a("\n#### By fps (in frames)\n")
    a("| fps | Datasets | Median frames | IQR | 10-90% |")
    a("|---|---|---|---|---|")
    for k, v in (c.get("frames_by_fps") or {}).items():
        a(qrow(k, v))
    a(f"\n- Undetermined reasons: " + ", ".join(f"{k} {v}" for k, v in c["undetermined_reasons"].items()) + ".")
    if c["state_eq_action"]:
        a(f"- state equals action in over 90% of rows (a copy): {len(c['state_eq_action'])}: " + ", ".join(c["state_eq_action"][:12]) + (" …" if len(c["state_eq_action"]) > 12 else ""))
    if c["state_eq_prev_action"]:
        a(f"- state equals the action from one frame earlier: {len(c['state_eq_prev_action'])}: " + ", ".join(c["state_eq_prev_action"][:12]))
    if c["gt_200ms"]:
        a("- Over 200 ms: " + ", ".join(f"{r} {ms}ms({f})" for r, ms, f in c["gt_200ms"][:10]))
    if c["le_0ms"]:
        a("- 0 ms or less (state ahead of command): " + ", ".join(f"{r} {ms}ms" for r, ms, f in c["le_0ms"][:10]))
    a("")

    v = S["video"]
    a("## 3. Video → state offset\n")
    a(f"- Of {v['cams']} measured cameras: {v['ok']} determined, {v['skipped']} skipped (" + ", ".join(f"{k} {n}" for k, n in v["skip_reasons"].items()) + ").")
    a(f"- Positive = video lags state. One value per camera: the median over episodes.\n")
    a("| Group | Cameras | Median ms | IQR ms | 10-90% ms |")
    a("|---|---|---|---|---|")
    a(qrow("All", v["all_ms"]))
    for k, d in v["by_kind"].items():
        a(qrow("Fixed cameras" if k == "fixed" else "Wrist cameras", d))
    for k, d in v["by_codec"].items():
        a(qrow(f"Codec {k}", d))
    a("\n#### By robot family\n")
    a("| Family | Cameras | Median ms | IQR ms | 10-90% ms |")
    a("|---|---|---|---|---|")
    for k, d in v["by_family"].items():
        a(qrow(k, d))
    ok = v["ok"]
    a(f"\n- |offset| > 0.5 frame: {pct(v['abs_gt_half_frame'], ok)}, > 1 frame: {pct(v['abs_gt_1_frame'], ok)}, > 2 frames: {pct(v['abs_gt_2_frame'], ok)}. > 50 ms: {pct(v['abs_gt_50ms'], ok)}, > 100 ms: {pct(v['abs_gt_100ms'], ok)}.")
    a(f"- Determined: fixed cameras {v['ok_by_kind'].get('fixed')}, wrist cameras {v['ok_by_kind'].get('wrist')}.")
    a(f"- Undetermined reasons: " + ", ".join(f"{k} {n}" for k, n in v["undetermined_reasons"].items()) + ".")
    if v.get("cam_pair_diff_ms"):
        d = v["cam_pair_diff_ms"]
        a(f"- Offset difference between two cameras of the same dataset: median {d['median']} ms, 90% {d['p90']} ms, max {d['max']} ms (n={d['n']}).")
    a("\n#### Cameras with the largest offset\n")
    a("| Dataset | Camera | ms | Frames | Corr | Kind |")
    a("|---|---|---|---|---|---|")
    for r, cam, ms, fr, co, k in v["largest"][:12]:
        a(f"| {r} | {cam.replace('observation.images.', '')} | {ms} | {fr} | {co} | {k} |")
    a("")

    an = S["anomalies"]
    a("## 4. Anomaly signals\n")
    a(f"- Datasets with at least one flag: {pct(an['any_flag'], an['n'])}.\n")
    a("| Flag | Datasets | Examples |")
    a("|---|---|---|")
    for k, n in an["by_flag"].items():
        a(f"| {k} | {pct(n, an['n'])} | {', '.join(an['examples'].get(k, [])[:4])} |")
    sr = an.get("state_repeat_frac")
    if sr:
        a(f"\n- Share of rows where the state equals the previous frame (per dataset): median {sr['median']}, 90% {sr['p90']}. Over 30%: {len(an['state_repeat_gt_30pct'])}: " +
          ", ".join(f"{r} {f}" for r, f in an["state_repeat_gt_30pct"][:8]))
    a("")

    a(f"\n- Share of repeated video frames while moving (per camera): over 2% {pct(S['dup_ratio_ge_2pct'], S['dup_cams'])}, over 10% {pct(S['dup_ratio_ge_10pct'], S['dup_cams'])}.\n")
    a("| Dataset | Camera | Repeated while moving | Repeated overall | Black frames |")
    a("|---|---|---|---|---|")
    for x in S["dup_ratio"][:12]:
        a(f"| {x['repo']} | {x['cam']} | {100 * x['ratio']:.1f}% | {100 * (x['dup_frac_all'] or 0):.1f}% | {x['black']} |")
    a("\n#### State spikes and quaternion flips (most spikes first)\n")
    a("| Dataset | Spikes | Quaternion flips | Dims with most spikes | Example (before, spike, after; working range) |")
    a("|---|---|---|---|---|")
    for x in S["spikes"][:15]:
        ex = x.get("example")
        exs = f"{ex[0]}: {ex[1]['values']} (range {ex[1]['range_p1_p99']})" if ex else ""
        dims = ", ".join(f"{k} {v}" for k, v in list((x.get("by_dim") or {}).items())[:3])
        a(f"| {x['repo']} | {x['count']} | {x['quat_flips']} | {dims} | {exs} |")
    a("")
    a("## 4-1. Conversions of the same source (DROID, Bridge)\n")
    a("| Dataset | Format | fps | action names (first few) | Command → state | Corr | Video offset ms |")
    a("|---|---|---|---|---|---|---|")
    for x in S["conversions"]:
        cmd = f"{x['cmd_ms']} ms" if x["cmd_status"] == "ok" else f"undetermined ({(x['cmd_reason'] or '')[:30]})"
        vid = ", ".join(f"{k} {v}" for k, v in x["video"].items())
        a(f"| {x['repo']} | {x['version']} | {x['fps']} | {', '.join(x['action'][:7])} | {cmd} | {x['cmd_corr']} | {vid} |")
    a("")

    nt = S["notation"]
    n = nt["n"]
    a("## 5. Units, coordinate frames and calibration in the metadata\n")
    a("| Item | Share |")
    a("|---|---|")
    a(f"| Units in action/state names (rad, deg, m, ...) | {pct(nt['units_in_names'], n)} |")
    a(f"| Units mentioned in README | {pct(nt['readme_units'], n)} |")
    a(f"| Either | {pct(nt['units_any'], n)} |")
    a(f"| Coordinate frame in names (base, world, tcp, ...) | {pct(nt['frame_in_names'], n)} |")
    a(f"| Coordinate frame mentioned in README | {pct(nt['readme_frame'], n)} |")
    a(f"| Either | {pct(nt['frame_any'], n)} |")
    a(f"| Calibration file or mention | {pct(nt['calibration'], n)} |")
    a(f"| Of those, calibration files in the repo | {pct(nt['calibration_files'], n)} |")
    a(f"| README is only the LeRobot template | {pct(nt['readme_template_only'], n)} |")
    a("\n- License: " + ", ".join(f"{k} {v}" for k, v in nt["license"].items()) + ".\n")

    g = S["group_compare"]
    a("## 6. Top 100 vs random 100\n")
    a("| | Measured | Computed timestamps | Command → state determined | Command → state median ms | Anomaly flags | Units labelled | Calibration labelled |")
    a("|---|---|---|---|---|---|---|---|")
    for k, x in g.items():
        a(f"| {'Top' if k == 'top' else 'Random'} | {x['n']} | {pct(x['synthetic'], x['n'])} | {pct(x['cmd_ok'], x['n'])} | "
          f"{(x['cmd_ms'] or {}).get('median', '-')} | {pct(x['flagged'], x['n'])} | {pct(x['units_any'], x['n'])} | {pct(x['calibration'], x['n'])} |")
    a("")

    va = S.get("validation") or []
    a("## 7. Validation: inject a known delay and recover it\n")
    a("The state (command → state) or the video motion energy (video → state) was shifted by -5, -3, -1, -0.5, +0.5, +1, +1.5, +2.5, +3, +5 frames (fractional shifts with a cubic spline), and I checked that the estimate moves by the same amount. Error = (estimate after shift - original estimate) - injected delay.\n")
    a("| Dataset | Target | Episodes | Mean abs error (frames) | ms | 95% | Max | Within 0.25 frame | Max error at dataset-median level |")
    a("|---|---|---|---|---|---|---|---|---|")
    for r in va:
        if r.get("error"):
            a(f"| {r['repo_id']} | failed | | {r['error'][:60]} | | | | | |")
            continue
        items = [("command → state", r.get("cmd_state") or {})] + [(f"video {k.replace('observation.images.', '')} ({x.get('kind')})", x)
                                                         for k, x in (r.get("video") or {}).items()]
        for name, x in items:
            o = x.get("overall")
            dm = x.get("dataset_median_level") or {}
            if not o:
                a(f"| {r['repo_id']} ({r.get('fps')}fps) | {name} | {x.get('episodes_used', 0)} | undetermined | | | | | |")
                continue
            a(f"| {r['repo_id']} ({r.get('fps')}fps) | {name} | {x.get('episodes_used')} | {o['mae_frames']} | {o['mae_ms']} | "
              f"{o['p95_abs_frames']} | {o['max_abs_frames']} | {round(100 * o['within_0p25_frame'])}% | {dm.get('max_abs_frames')} frames ({dm.get('max_abs_ms')} ms) |")
    a("")
    parts = os.path.join(REP, "parts")
    os.makedirs(parts, exist_ok=True)
    open(os.path.join(parts, "body.md"), "w").write("\n".join(L) + "\n")
    if all(os.path.exists(os.path.join(parts, f"{p}.md")) for p in ("head", "tail", "appendix")):
        doc = "".join(open(os.path.join(parts, f"{p}.md")).read() for p in ("head", "body", "tail", "appendix"))
        open(os.path.join(REP, "summary_en.md"), "w").write(doc)
    print("ok", len(L))


if __name__ == "__main__":
    main()
