"""Apply the predeclared technical gate and isolate a low-effort F2 replication."""
import argparse
import fcntl
import json
import os
import time
import threading

from . import followup as f
from .inkling_short import guard

MODEL = f.INKLING
DATA = f.ROOT / "data/f2_low"
RAW = f.ROOT / "outputs/raw/f2_low"
CHECK = DATA / "diagnostic.jsonl"
SHA = "144633504a21d2b00634bf184337d72b2ff333324604e6112a19ff40c23d1b50"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def folder(key):
    return RAW / key / f.batch.model_slug([MODEL])


def verified(key, path, count):
    directory = folder(key)
    record = json.loads((directory/"run_record.json").read_text())
    require(record["status"] == "complete" and not record["outputs"]["unreadable_lines"], "Incomplete stage")
    require(record["settings"]["model_chain"] == [MODEL] and
            record["settings"]["settings"][MODEL]["thinking_level"] == "low", "Wrong configuration")
    rows = f.read_answers(directory, path, MODEL)
    require(len(rows) == count, "Missing samples")
    for r in rows.values():
        require(r["status"] in {"ok","malformed"} and r["variant"] == "free"
                and r["served_model"] == MODEL and r["cost_usd"] == r["worst_case_cost_usd"] == 0
                and all(c["settings"]["thinking_level"] == "low" for c in [*r["earlier_calls"], r["call"]]),
                "Wrong deployment, error or cost")
    valid = {tid:r for tid,r in rows.items() if r["status"]=="ok"}
    trunc = sum(r["status"]=="malformed" and r["call"]["error_type"]=="truncated_empty" for r in rows.values())
    initial = sum(r["earlier_calls"][0]["length_retry_used"] if r["earlier_calls"] else
                  r["call"]["length_retry_used"] for r in rows.values())
    print(f"{key}: {len(valid)}/{count} valid, {initial} initial length retries, {trunc} truncated empty",flush=True)
    return valid


def run_stage(key, path, count, seed):
    if not folder(key).exists():
        args = f.arguments("inkling","F2",key,path,seed)
        args[args.index("--run-name")+1] = "f2_low/" + key
        stop = threading.Event()
        watcher = threading.Thread(target=guard, args=(stop, folder(key)), daemon=True)
        watcher.start()
        try:
            code = f.batch.main(args + ["--thinking-level","low","--concurrency","2","--rpm","5"])
        finally:
            stop.set()
            watcher.join()
        require(code == 0, "Batch did not finish")
    return verified(key,path,count)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--continue-if-qualified", action="store_true")
    args = parser.parse_args()
    with (RAW/"gate.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        require(f.followup_registered() and f.file_sha256(CHECK)==SHA, "Changed inputs")
        require(f.dumps_jsonl(f.pick_trials())==f.PICK_FILE.read_text(), "Changed original design")
        if args.continue_if_qualified:
            (RAW/"gate.pid").write_text(str(os.getpid()))
            while json.loads((folder("diagnostic")/"run_record.json").read_text())["status"]=="running":
                time.sleep(10)
        valid = verified("diagnostic",CHECK,10)
        if len(valid)<9:
            print("Below 9/10. No expansion.",flush=True)
            return
        if args.continue_if_qualified:
            picks = run_stage("picks",f.PICK_FILE,80,131)
            require(picks, "No valid proposals")
            trials = f.final_trials({k.removesuffix("-pick"):v["choice"] for k,v in picks.items()})
            require(len(trials)==4*len(picks), "Incomplete arms")
            path = DATA/"replays.jsonl"
            f.write(path,trials)
            run_stage("replays",path,len(trials),132)


if __name__=="__main__":
    main()
