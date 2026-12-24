"""Wait for the T1 core worker, then verify and run only the registered free 480-item supplement."""
from collections import Counter
import fcntl
import json
import subprocess

from . import batch, core_run as core
from .runlog import TRANSIENT_FAILURES

MODEL = "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free"
TAG = "refs/tags/sae-prereg-v1"
COMMIT = "002031c195955c83bb2a97e3f7359da2f4d7c163"
SUPPLEMENT = "exploratory_k4"
# Generated after registration, recorded in the dated coder log.
PLAN = {
    "k10_pairs_k4": (125, 160, "7f67c78e7b50cc2ea2146801ae8b216b9e768043d0f502b7c8659fd2607c20bf"),
    "core_a_k4": (121, 1040, "03578f2c93549f5cb9625f6fcdc5eceb2db80b00a02d39a2c2d5bd3a260446cb"),
    "core_b_k4": (122, 1040, "49b16b1e2afcdeb1da43c7243c33077985852646f4c91231ecd9fddb15d7b31d"),
    SUPPLEMENT: (123, 480, "92490d56f24d90a11a89c09694e291960b053efaf6a571786e5f6c3347eab86b"),
}


def verify_registration():
    repo = core.ROOT.parent
    if subprocess.check_output(["git", "rev-parse", "--verify", TAG + "^{commit}"], cwd=repo).decode().strip() != COMMIT:
        raise ValueError("Unexpected Study 1 registration")
    pinned = [core.FROZEN, core.FROZEN.with_name("study1_pilot_estimands.csv"),
              core.ROOT / "coord/preregistration_study1.md"]
    pinned += [core.ROOT / "harness" / f"{name}.py" for name in
               ("__init__", "batch", "core_run", "ledger", "llm_client", "parse", "providers", "ratelimit", "runlog")]
    subprocess.run(["git", "diff", "--quiet", COMMIT, "--", *(str(p.relative_to(repo)) for p in pinned)],
                   cwd=repo, check=True)
    if json.loads(core.FROZEN.read_text())["replication_model"] != MODEL:
        raise ValueError("Wrong T1 deployment")
    log = (core.ROOT / "coord/coder_log.md").read_text().splitlines()
    for part, (_, count, digest) in PLAN.items():
        path = core.design(part)
        if (f"| {path.name} | {count} | {digest} |" not in log or core.digest(path) != digest
                or len(batch.load_trials(path)) != count):
            raise ValueError(f"Changed design: {part}")


def arguments(part):
    return ["--trials", str(core.design(part).relative_to(core.ROOT.parent)), "--study", "S1",
            "--stage", "confirmatory", "--run-name", f"study1/confirmatory/{part}", "--model", MODEL,
            "--samples", "1", "--pin", "unit", "--order", "unit-shuffle", "--layout", "nested", "--sweeps", "2",
            "--on-daily-quota", "wait", "--max-daily-pauses", "10", "--max-output-tokens", "8192",
            "--shuffle-seed", str(PLAN[part][0])]


def verified_complete(part):
    """Allow an interrupted supplement only with a consistent, resumable checkpoint."""
    folder = core.directory(part, MODEL)
    path = folder / "run_record.json"
    seed, count, digest = PLAN[part]
    if not path.exists():
        if folder.exists() and any(folder.iterdir()):
            raise ValueError(f"Untracked files in {folder}")
        return False
    run = json.loads(path.read_text())
    if part != SUPPLEMENT and run["status"] != "complete":
        return False
    cfg = batch.RunConfig(f"study1/confirmatory/{part}/{folder.name}", [MODEL],
                          batch.GenerationSettings(max_output_tokens=8192), 1, pin="unit")
    settings, model = run["settings"], run["model"]
    if (run["status"] not in {"complete", "aborted", "incomplete", "interrupted"} or run["dry_run"]
            or run["run_name"] != cfg.run_name or run["study"] != "S1" or run["stage"] != "confirmatory"
            or model["requested"] != MODEL or model["fallback_chain"] or model["api_hosts"] != ["tinker.thinkingmachines.dev"]
            or run["trials"]["sha256"] != digest or run["trials"]["samples_planned"] != count
            or settings["settings_sha256"] != cfg.settings_sha256() or settings["shuffle_seed"] != seed
            or settings["order"] != "unit-shuffle" or settings["layout"] != "nested" or settings["sweeps"] != 2
            or any(settings[k] != v for k, v in cfg.fingerprint().items())
            or not run["sessions"] or any(s["argv"] != arguments(part) for s in run["sessions"])):
        raise ValueError(f"Unexpected settings or identity: {part}")
    log = folder / "calls.jsonl"
    if (run["outputs"]["raw_sha256"] != core.digest(log) or run["outputs"]["unreadable_lines"]
            or run["outputs"]["choices_sha256"] != core.digest(folder / "choices.csv")):
        raise ValueError(f"Changed output: {part}")
    trials = {t.trial_id: t for t in batch.load_trials(core.design(part))}
    latest = {}
    for row in core.study1.load_jsonl(log):
        tid = row["trial_id"]
        trial = trials.get(tid)
        if (trial is None or row["key"] != batch.sample_key(tid, 0) or row["sample_index"] != 0
                or row["record_type"] != "sample" or row["run_name"] != cfg.run_name
                or row["unit_id"] != trial.meta["matched_set_id"] or row["prompt_sha256"] != trial.prompt_sha256
                or row["settings_sha256"] != cfg.settings_sha256() or row["requested_model"] != MODEL
                or row["pinned_model"] != MODEL or row["cost_usd"] or row["worst_case_cost_usd"]
                or latest.get(tid) in core.study1.RAN):
            raise ValueError(f"Unexpected or repeated sample: {tid}")
        for call in [*row["earlier_calls"], row["call"]]:
            if (call["requested_model"] != MODEL or call["served_model"] not in (None, MODEL)
                    or call["fallback_models"] or call["api_host"] != "tinker.thinkingmachines.dev"
                    or call["model_version"] not in (None, MODEL.split("/", 1)[1])
                    or call["prompt_sha256"] != trial.prompt_sha256):
                raise ValueError(f"Inconsistent T1 call: {tid}")
        latest[tid] = row["status"]
        if row["status"] == "failed" and row["error_type"] in TRANSIENT_FAILURES:
            continue
        if (row["status"] not in core.study1.RAN or row["served_model"] != MODEL or row["variant"] != "free"
                or row["model_version"] != MODEL.split("/", 1)[1]):
            raise ValueError(f"Invalid T1 outcome: {tid}")
    if Counter(latest.values()) != run["counts"]["status"]:
        raise ValueError(f"Inconsistent sample counts: {part}")
    return core.complete(part, MODEL, count)


def main():
    with (core.RAW / "t1_supplement.lock").open("a") as owner, (core.RAW / "t1.lock").open("a") as worker:
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print("Waiting for the T1 core lock", flush=True)
        fcntl.flock(worker, fcntl.LOCK_EX)
        verify_registration()
        for part in PLAN:
            if part != SUPPLEMENT and not verified_complete(part):
                print(f"Stopped before the supplement. Incomplete {part}.", flush=True)
                return 2
        if verified_complete(SUPPLEMENT):
            return 0
        code = batch.main(arguments(SUPPLEMENT))
        return code or (0 if verified_complete(SUPPLEMENT) else 2)


if __name__ == "__main__":
    raise SystemExit(main())
