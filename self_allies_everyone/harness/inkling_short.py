"""Reduced exploratory continuation. See coord/inkling_reduction.md."""
import fcntl
import json
import os
import signal
import threading
from collections import Counter
from . import followup as f
from . import followup_supervisor as sup

ROOT = f.RAW.parent / "followup_short"
DATA = f.DATA.parent / "followup_short"
MODEL = f.MODELS["inkling"]
SLUG = f.batch.model_slug([MODEL])


def verify(ok, msg):
    if not ok:
        raise ValueError(msg)


def plan():
    verify(f.followup_registered(), "Registration mismatch")
    for file, spec in json.loads((f.DATA/"manifest.json").read_text())["files"].items():
        verify(f.file_sha256(f.DATA/file) == spec["sha256"], "Changed trial file")
    record = json.loads((f.folder("inkling", "f2_picks")/"run_record.json").read_text())
    verify(record["status"] == "interrupted", "Await a clean proposal checkpoint")
    rows = f.read_answers(f.folder("inkling","f2_picks"), f.PICK_FILE, MODEL)
    verify(len(rows) >= 60 and sum(r["status"]=="malformed" for r in rows.values()) > .15*len(rows),
           "No early stop")
    verify(not any(f.folder("inkling",k).exists() for k in ("f2_finals","f1")), "Existing downstream run")
    replay = f.final_trials(f.read_picks("inkling"))
    trials = list(map(json.loads, f.F1_FILE.read_text().splitlines()))
    ids = list(dict.fromkeys(r["matched_set_id"] for r in trials))[:10]
    subset = [r for r in trials if r["matched_set_id"] in ids]
    verify(Counter(r["matched_set_id"] for r in subset) == dict.fromkeys(ids,24), "Incomplete sets")
    verify(all(len({json.dumps(r["version"],sort_keys=True) for r in subset if r["matched_set_id"]==sid})==24 for sid in ids), "Duplicate cells")
    return [("F2","f2_finals",replay,132), ("F1","f1",subset,133)]


def guard(stop, folder):
    while not stop.wait(15):
        rows, bad = f.read_jsonl(folder/"calls.jsonl")
        c = sup.counts("inkling",[r for r in rows if r.get("record_type")=="sample"])
        if c["from_another_model"] or (c["saved"]>=60 and max(c["unreadable"],c["failed"])>.15*c["saved"]):
            print("Technical stop",c,flush=True)
            os.kill(os.getpid(),signal.SIGINT)
            return


def main():
    with (f.RAW/"short.lock").open("a") as waiter, (f.RAW/"inkling.lock").open("a") as owner:
        fcntl.flock(waiter,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print("Waiting for prior worker to finish saving its checkpoint", flush=True)
        fcntl.flock(owner,fcntl.LOCK_EX)
        jobs = plan()
        ROOT.mkdir(exist_ok=True)
        DATA.mkdir(exist_ok=True)
        for _,key,trials,_ in jobs:
            f.write(DATA/(key+".jsonl"),trials)
        (ROOT/"worker.pid").write_text(str(os.getpid()))
        for study,key,trials,seed in jobs:
            path = DATA/(key+".jsonl")
            folder = ROOT/key/SLUG
            if folder.exists():
                verify(len(f.read_answers(folder,path,MODEL))==len(trials) and
                       json.loads((folder/"run_record.json").read_text())["status"]=="complete",
                       "Inspect existing partial stage before resuming")
                continue
            args = f.arguments("inkling",study,key,path,seed)
            args[args.index("--run-name")+1] = "followup_short/"+key
            stop = threading.Event()
            watcher = threading.Thread(target=guard,args=(stop,folder),daemon=True)
            watcher.start()
            try:
                code = f.batch.main(args)
            finally:
                stop.set()
                watcher.join()
            if code:
                return code
            verify(len(f.read_answers(folder,path,MODEL))==len(trials) and
                   json.loads((folder/"run_record.json").read_text())["status"]=="complete","Incomplete stage")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
