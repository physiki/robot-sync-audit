#!/usr/bin/env python3
"""Pick targets: LeRobot-tagged, not gated, real robot, has action + observation.state + video.
Top 100 by downloads + 100 random from the rest (fixed seed). Output lists/targets.jsonl, screening log lists/screen.jsonl."""
import gzip, json, os, random, re, sys, time
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
from huggingface_hub import hf_hub_download
from huggingface_hub.errors import HfHubHTTPError, EntryNotFoundError, RemoteEntryNotFoundError, RepositoryNotFoundError, GatedRepoError

HERE = os.path.dirname(os.path.abspath(__file__))
SEED = 20261229
N_TOP, N_RAND = 100, 100
SIM_RE = re.compile(r"(^|[^a-z])(sim|simulation|simulated|mujoco|isaac|pybullet|gazebo|sapien|maniskill|robosuite|"
                    r"libero|metaworld|meta_world|calvin|rlbench|robocasa|robotwin|mimicgen|dexmimicgen|gym|genesis|"
                    r"omnigibson|behavior|pusht|xarm_lift|aloha_sim|virtual)([^a-z]|$)", re.I)
HUMAN_RE = re.compile(r"(^|[^a-z])(egocentric|hubego|first.?person|human.?videos?|hand.?videos?|epic.?kitchens?|ego4d|"
                      r"human.?demos?.?videos?)([^a-z]|$)", re.I)
ACTION_KEYS = ["action", "actions", "action.joints", "action.joint_position"]
STATE_KEYS = ["observation.state", "observation.states", "observation.joint_state", "state"]

def prefilter(d):
    if d.get("gated") not in (False, None, "false"):
        return "gated"
    if d.get("private") or d.get("disabled"):
        return "private/disabled"
    text = d["id"] + " " + " ".join(d.get("tags") or [])
    if SIM_RE.search(text.replace("/", " ")):
        return "sim (name/tags)"
    if HUMAN_RE.search(text):
        return "human video (name/tags)"
    return None

def screen(repo, cache):
    for i in range(6):
        try:
            p = hf_hub_download(repo, "meta/info.json", repo_type="dataset", cache_dir=cache)
            break
        except (EntryNotFoundError, RemoteEntryNotFoundError):
            return {"ok": False, "why": "no meta/info.json"}
        except (RepositoryNotFoundError, GatedRepoError) as e:
            return {"ok": False, "why": type(e).__name__}
        except HfHubHTTPError as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            if code == 429 or (code and code >= 500):
                time.sleep(30 * (i + 1)); continue
            return {"ok": False, "why": f"http {code}"}
        except Exception as e:
            time.sleep(10); last = e
    else:
        return {"ok": False, "why": "download failed"}
    try:
        info = json.load(open(p))
    except Exception:
        return {"ok": False, "why": "broken info.json"}
    v = str(info.get("codebase_version", "?"))
    f = info.get("features", {})
    rt = info.get("robot_type")
    cams = [k for k, x in f.items() if x.get("dtype") == "video" and not (x.get("info") or {}).get("video.is_depth_map")]
    o = {"version": v, "robot_type": rt, "fps": info.get("fps"), "cams": len(cams),
         "episodes": info.get("total_episodes"), "frames": info.get("total_frames")}
    if not v.startswith(("v2", "v3")):
        return {**o, "ok": False, "why": f"format {v}"}
    if not any(k in f for k in ACTION_KEYS):
        return {**o, "ok": False, "why": "no action"}
    if not any(k in f for k in STATE_KEYS):
        return {**o, "ok": False, "why": "no state"}
    if not cams:
        return {**o, "ok": False, "why": "no video"}
    if rt and SIM_RE.search(str(rt)):
        return {**o, "ok": False, "why": "sim(robot_type)"}
    if not (info.get("total_frames") or 0) >= 60:
        return {**o, "ok": False, "why": "fewer than 60 frames"}
    return {**o, "ok": True}

def main():
    allp = os.path.join(HERE, "lists/all_lerobot.jsonl.gz")  # Hub snapshot from list_all.py
    rows = [json.loads(l) for l in gzip.open(allp, "rt", encoding="utf-8")]
    rows.sort(key=lambda d: -(d.get("downloads") or 0))
    for i, d in enumerate(rows):
        d["rank"] = i + 1
    scp = os.path.join(HERE, "lists/screen.jsonl")
    done = {}
    if os.path.exists(scp):
        for l in open(scp):
            o = json.loads(l); done[o["id"]] = o
    cache = os.path.join(HERE, "cache/_screen")
    out = open(scp, "a")
    def check(d):
        if d["id"] in done:
            return done[d["id"]]
        why = prefilter(d)
        if why:
            o = {"id": d["id"], "ok": False, "why": why, "pre": True}
        else:
            o = {"id": d["id"], **screen(d["id"], cache)}
            time.sleep(0.25)
        o.update({"rank": d["rank"], "downloads": d.get("downloads")})
        done[d["id"]] = o
        out.write(json.dumps(o, ensure_ascii=False) + "\n"); out.flush()
        return o
    targets = []
    top_ids = set()
    for d in rows:
        o = check(d)
        if o["ok"]:
            targets.append({**o, "group": "top"}); top_ids.add(d["id"])
            if len(top_ids) >= N_TOP:
                break
    last_rank = max(t["rank"] for t in targets)
    print("top done, last rank", last_rank, "screened", len(done), flush=True)
    rest = [d for d in rows if d["rank"] > last_rank and not prefilter(d)]
    print("rest candidates after prefilter", len(rest), "of", len(rows) - last_rank, flush=True)
    rng = random.Random(SEED)
    rng.shuffle(rest)
    nr = 0
    tried = 0
    for d in rest:
        o = check(d); tried += 1
        if o["ok"]:
            targets.append({**o, "group": "random"}); nr += 1
            if nr >= N_RAND:
                break
    print("random done, tried", tried, flush=True)
    with open(os.path.join(HERE, "lists/targets.jsonl"), "w") as f:
        for t in targets:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    meta = {"seed": SEED, "n_all": len(rows), "top_last_rank": last_rank, "rest_prefiltered": len(rest),
            "random_tried": tried, "n_top": len(top_ids), "n_random": nr,
            "listed_at": time.strftime("%Y-%m-%d %H:%M")}
    json.dump(meta, open(os.path.join(HERE, "lists/targets_meta.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(meta), flush=True)

if __name__ == "__main__":
    main()
