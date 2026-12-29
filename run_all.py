#!/usr/bin/env python3
"""Audit the datasets in lists/targets.jsonl, 2-3 at a time (nice 19). Resumable: datasets with a result are skipped.

Usage: python run_all.py [--jobs 3] [--timeout 1200] [--only top|random] [--limit N] [--retry-failed]
Order: top 20 -> rest of top -> random.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
RES = os.path.join(HERE, "results")
CACHE = os.path.join(HERE, "cache")
LOG = os.path.join(HERE, "logs/run.log")
DISK_CAP = 20 * 1024 ** 3


def out_path(repo):
    return os.path.join(RES, repo.replace("/", "__") + ".json")


def du(path):
    tot = 0
    for root, _, files in os.walk(path):
        for f in files:
            try:
                tot += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                pass
    return tot


def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def one(t, timeout):
    repo = t["id"]
    while du(CACHE) > DISK_CAP:
        time.sleep(20)
    t0 = time.time()
    cmd = ["nice", "-n", "19", PY, "-I", os.path.join(HERE, "audit.py"), repo, "--out", RES, "--cache", CACHE]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        tail = (p.stdout or "").strip().splitlines()[-1:] or (p.stderr or "").strip().splitlines()[-2:]
        brief = tail[-1] if tail else ""
        if not os.path.exists(out_path(repo)):
            raise RuntimeError(f"no result file (exit {p.returncode}): {(p.stderr or '')[-400:]}")
    except subprocess.TimeoutExpired:
        brief = "timeout"
        r = {"repo_id": repo, "status": "failed", "error": f"timeout {timeout}s", "group": t.get("group")}
        json.dump(r, open(out_path(repo), "w"), ensure_ascii=False)
        shutil.rmtree(os.path.join(CACHE, repo.replace("/", "__")), ignore_errors=True)
    except Exception as e:
        brief = f"runner error {e}"[:300]
        r = {"repo_id": repo, "status": "failed", "error": brief, "group": t.get("group")}
        json.dump(r, open(out_path(repo), "w"), ensure_ascii=False)
    # attach target info
    try:
        r = json.load(open(out_path(repo)))
        r["target"] = {k: t.get(k) for k in ("group", "rank", "downloads")}
        json.dump(r, open(out_path(repo), "w"), ensure_ascii=False, indent=1)
    except Exception:
        pass
    return repo, round(time.time() - t0), brief


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=1200)
    ap.add_argument("--only")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--retry-failed", action="store_true")
    a = ap.parse_args()
    os.makedirs(RES, exist_ok=True)
    ts = [json.loads(l) for l in open(os.path.join(HERE, "lists/targets.jsonl"))]
    top = sorted([t for t in ts if t["group"] == "top"], key=lambda t: t["rank"])
    rnd = [t for t in ts if t["group"] == "random"]
    order = top[:20] + top[20:] + rnd
    if a.only:
        order = [t for t in order if t["group"] == a.only]
    todo = []
    for t in order:
        p = out_path(t["id"])
        if os.path.exists(p):
            if not a.retry_failed:
                continue
            try:
                if json.load(open(p)).get("status") == "ok":
                    continue
            except Exception:
                pass
        todo.append(t)
    if a.limit:
        todo = todo[:a.limit]
    log(f"start: {len(todo)} left (jobs={a.jobs})")
    done = 0
    with ThreadPoolExecutor(a.jobs) as ex:
        futs = {}
        it = iter(todo)
        for t in it:
            futs[ex.submit(one, t, a.timeout)] = t
            if len(futs) >= a.jobs:
                break
        while futs:
            for f in as_completed(list(futs)):
                t = futs.pop(f)
                repo, sec, brief = f.result()
                done += 1
                log(f"[{done}/{len(todo)}] {repo} {sec}s {brief[:400]}")
                nxt = next(it, None)
                if nxt is not None:
                    time.sleep(2)  # go easy on the Hugging Face Hub
                    futs[ex.submit(one, nxt, a.timeout)] = nxt
                break
    log("done")


if __name__ == "__main__":
    main()
