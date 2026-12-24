"""Serial, free-only W4 extensions. Read the closed Study 1 record without re-evaluating it."""
from collections import Counter
import csv
from dataclasses import dataclass
import fcntl
import json
import shlex

from . import batch, core_run as core, t1_supplement as t1
from .runlog import TRANSIENT_FAILURES

CLOSE = "5c0e16570afc1b457c7cf5471fff2c68d728791b6a39ef3d5e4a67db71d20a16"
PROBE = "ff4123f0063be83dbc659ab8418d282516d0c62718a01712b713b566c7b446e9"


@dataclass(frozen=True)
class Job:
    name: str
    design: str
    seed: int
    count: int
    sha: str

    @property
    def study(self):
        return {"study1": "S1", "study4": "S4"}[self.name.split("/")[0]]

    @property
    def stage(self):
        return self.name.split("/")[1]

    @property
    def directory(self):
        return core.ROOT / "outputs/raw" / self.name / batch.model_slug([t1.MODEL])

    def args(self):
        return ["--trials", f"self_allies_everyone/{self.design}", "--study", self.study,
                "--stage", self.stage, "--run-name", self.name, "--model", t1.MODEL,
                "--samples", "1", "--pin", "unit", "--order", "unit-shuffle", "--layout", "nested",
                "--sweeps", "2", "--on-daily-quota", "wait", "--max-daily-pauses", "10",
                "--temperature", "1", "--max-output-tokens", "8192", "--shuffle-seed", str(self.seed),
                *(["--bucket", "C"] if self.study == "S4" else [])]


PLAN = (
    Job("study1/confirmatory/core_c_k4", "data/study1/trials_conf_core_c_k4.jsonl", 126, 520,
        "30db33024dc7096badee3980d9024a162f03abb22a9b7a8ae722fbe97de61e49"),
    Job("study4/costgrid", "data/study4/trials_costgrid.jsonl", 145, 240,
        "a5c3cde357b3212cf885ed07d3cc437f4ee3caf65b6b7f6b799f3c9c8c0aed7d"),
)


def check_close():
    t1.verify_registration()
    if not all(t1.verified_complete(part) for part in t1.PLAN):
        raise ValueError("Pending registered Inkling work")
    path = core.ROOT / "outputs/tables/study1_close/manifest.json"
    if core.digest(path) != CLOSE:
        raise ValueError("Unexpected final Study 1 snapshot")
    for name, sha in json.loads(path.read_text())["sha256"].items():
        if core.digest(core.ROOT / name) != sha:
            raise ValueError(f"Changed Study 1 source: {name}")


def check_probe():
    log = core.ROOT / "outputs/raw/study4/probe" / batch.model_slug([t1.MODEL]) / "calls.jsonl"
    with (core.ROOT / "outputs/tables/study4_probe_floor.csv").open() as stream:
        rows = [row for row in csv.DictReader(stream) if row["model"] == t1.MODEL]
    if (core.digest(log) != PROBE or len(rows) != 1 or rows[0]["valid"] != "240"
            or float(rows[0]["yield_rate_v90"]) != 0 or rows[0]["recommend_cost_grid"] != "True"):
        raise ValueError("Unverified auction eligibility")


def complete(job):
    """Verify the journal before skipping, resuming or proceeding to the second job."""
    design = core.ROOT / job.design
    trials = {t.trial_id: t for t in batch.load_trials(design)}
    if core.digest(design) != job.sha or len(trials) != job.count:
        raise ValueError(f"Unexpected design: {job.name}")
    folder = job.directory
    record = folder / "run_record.json"
    if not record.exists():
        if folder.exists() and any(folder.iterdir()):
            raise ValueError(f"Untracked output in {folder}")
        return False
    run = json.loads(record.read_text())
    cfg = batch.RunConfig(f"{job.name}/{folder.name}", [t1.MODEL],
                          batch.GenerationSettings(max_output_tokens=8192), 1, pin="unit")
    model, settings = run["model"], run["settings"]
    journal = folder / "calls.jsonl"
    if (run["status"] not in {"complete", "aborted", "incomplete", "interrupted"} or run["dry_run"]
            or run["run_name"] != cfg.run_name or run["study"] != job.study or run["stage"] != job.stage
            or model["requested"] != t1.MODEL or model["fallback_chain"]
            or model["api_hosts"] != ["tinker.thinkingmachines.dev"]
            or not run["sessions"] or any(s["argv"] != job.args() for s in run["sessions"])
            or run["trials"]["sha256"] != job.sha or run["trials"]["samples_planned"] != job.count
            or settings["shuffle_seed"] != job.seed or settings["settings_sha256"] != cfg.settings_sha256()
            or any(settings[k] != v for k, v in cfg.fingerprint().items())
            or run["outputs"]["raw_sha256"] != core.digest(journal) or run["outputs"]["unreadable_lines"]
            or run["outputs"]["choices_sha256"] != core.digest(folder / "choices.csv")):
        raise ValueError(f"Unexpected checkpoint: {job.name}")
    latest = {}
    for row in core.study1.load_jsonl(journal):
        tid = row["trial_id"]
        trial = trials.get(tid)
        if (trial is None or row["record_type"] != "sample" or row["run_name"] != cfg.run_name
                or row["key"] != batch.sample_key(tid, 0) or row["sample_index"] != 0
                or row["prompt_sha256"] != trial.prompt_sha256 or row["unit_id"] != trial.meta["matched_set_id"]
                or row["settings_sha256"] != cfg.settings_sha256() or row["requested_model"] != t1.MODEL
                or row["pinned_model"] != t1.MODEL or row["cost_usd"] or row["worst_case_cost_usd"]
                or latest.get(tid) in core.study1.RAN):
            raise ValueError(f"Unexpected or repeated sample: {tid}")
        for call in [*row["earlier_calls"], row["call"]]:
            if (call["requested_model"] != t1.MODEL or call["served_model"] not in (None, t1.MODEL)
                    or call["fallback_models"] or call["api_host"] != "tinker.thinkingmachines.dev"
                    or call["prompt_sha256"] != trial.prompt_sha256):
                raise ValueError(f"Unexpected call: {tid}")
        latest[tid] = row["status"]
        if row["status"] == "failed" and row["error_type"] in TRANSIENT_FAILURES:
            continue
        if (row["status"] not in core.study1.RAN or row["served_model"] != t1.MODEL
                or row["variant"] != "free" or row["model_version"] != t1.MODEL.split("/", 1)[1]):
            raise ValueError(f"Unexpected outcome: {tid}")
    if Counter(latest.values()) != run["counts"]["status"]:
        raise ValueError("Inconsistent status counts")
    if run["status"] != "complete":
        return False
    if latest.keys() != trials.keys() or not set(latest.values()) <= core.study1.RAN:
        raise ValueError("Incomplete W4 journal")
    return True


def main():
    with (core.RAW / "t1.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check_close()
        for job in PLAN:
            if job.study == "S4":
                check_probe()
            if complete(job):
                continue
            print(shlex.join(job.args()), flush=True)
            result = batch.main(job.args())
            if result or not complete(job):
                return result or 2
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
