import json, sys, numpy as np
R = json.load(open(sys.argv[1]))
F = 1000 / 15.0
def q(x):
    x = np.asarray(x, float)
    if len(x) == 0: return "n=0"
    return f"n={len(x)} med {np.median(x):.1f} mean {x.mean():.1f} IQR {np.percentile(x,25):.1f}~{np.percentile(x,75):.1f} p10~p90 {np.percentile(x,10):.1f}~{np.percentile(x,90):.1f} MAE {np.abs(x).mean():.1f} medAE {np.median(np.abs(x)):.1f}"
eps = [r for r in R if "cams" in r]
print("episodes", len(eps), "labs", len(set(r["lab"] for r in eps)), "success", sum(r["success"] for r in eps))
allgt = {"ec": [], "fr": [], "rc": []}
for r in eps:
    for c in r["cams"].values():
        allgt["ec"].append(c["gt_ec_ms"]["median"]); allgt["fr"].append(c["gt_fr_ms"]["median"]); allgt["rc"].append(c["gt_ec_robotclock_ms"]["median"])
for k, v in allgt.items(): print("GT", k, q(v))
print("GT within-episode p5~p95 (ec)", np.median([c["gt_ec_ms"]["p5"] for r in eps for c in r["cams"].values()]), np.median([c["gt_ec_ms"]["p95"] for r in eps for c in r["cams"].values()]))
print("step ms", q([r["step_ms"]["median"] for r in eps]))
print("latency const", set(tuple(c["latency_const_ms"]) for r in eps for c in r["cams"].values()))
print("frame age at read", q([c["frame_age_at_read_ms"]["median"] for r in eps for c in r["cams"].values()]))
print("frame interval", q([c["frame_interval_ms"]["median"] for r in eps for c in r["cams"].values()]), "repeats", sum(c["repeat_frames"] for r in eps for c in r["cams"].values()))
print("mp4 frames - steps", sorted(set(c["mp4_frames"] - r["n_steps"] for r in eps for c in r["cams"].values())))
for role in ("wrist", "ext1", "ext2", "ext"):
    roles = ("ext1", "ext2") if role == "ext" else (role,)
    for variant in ("est", "est_joints_only"):
        est, e_ec, e_fr, corr, rec, rfr = [], [], [], [], [], []
        und = 0
        for r in eps:
            for rl in roles:
                c = r["cams"].get(rl)
                if not c: continue
                e = c.get(variant, {})
                if e.get("status") != "ok": und += 1; continue
                ms = e["lag"] * F
                est.append(ms); e_ec.append(ms - c["gt_ec_ms"]["median"]); e_fr.append(ms - c["gt_fr_ms"]["median"]); corr.append(e["corr"])
                if c["resid_ec"].get("status") == "ok": rec.append(c["resid_ec"]["lag"] * F)
                if c["resid_fr"].get("status") == "ok": rfr.append(c["resid_fr"]["lag"] * F)
        print(f"\n== {role} {variant}: determined {len(est)}, undetermined {und}")
        print("  est ms   ", q(est))
        print("  err vs ec", q(e_ec))
        print("  err vs fr", q(e_fr))
        print("  resid ec ", q(rec))
        print("  resid fr ", q(rfr))
        print("  corr     ", q(corr))
        if est:
            e = np.array(e_fr); print("  |err_fr|>1frame", (np.abs(e) > F).mean().round(2), ">0.5f", (np.abs(e) > F/2).mean().round(2))
