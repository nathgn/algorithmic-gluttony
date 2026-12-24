"""T1 supplement scheduling, offline. Only temporary locks and synthetic records are used."""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import threading

import pytest

from self_allies_everyone.harness import t1_supplement as s


@pytest.fixture
def raw(tmp_path, monkeypatch):
    root = tmp_path / "self_allies_everyone"
    raw = root / "outputs/raw/study1/confirmatory"
    raw.mkdir(parents=True)
    monkeypatch.setattr(s.core, "ROOT", root)
    monkeypatch.setattr(s.core, "RAW", raw)
    monkeypatch.setattr(s.batch, "main", lambda args: pytest.fail("Unexpected dispatch"))
    return raw


def test_waiter_is_single_and_checks_only_inside_core_lock(raw, monkeypatch):
    entered, checked = threading.Event(), threading.Event()
    flock = fcntl.flock

    def watch(handle, flags):
        if flags == fcntl.LOCK_EX:
            entered.set()
        flock(handle, flags)

    monkeypatch.setattr(s.fcntl, "flock", watch)
    monkeypatch.setattr(s, "verify_registration", checked.set)
    with ThreadPoolExecutor(max_workers=1) as pool, (raw / "t1.lock").open("a") as lock:
        flock(lock, fcntl.LOCK_EX)
        waiting = pool.submit(s.main)
        assert entered.wait(3) and not checked.is_set()
        with pytest.raises(BlockingIOError):
            s.main()
        flock(lock, fcntl.LOCK_UN)
        assert waiting.result(timeout=3) == 2 and checked.is_set()


def test_registered_only_free_arguments_and_idempotence(raw, monkeypatch):
    monkeypatch.setattr(s, "verify_registration", lambda: None)
    dispatched = []
    monkeypatch.setattr(s, "verified_complete", lambda part: part != s.SUPPLEMENT or bool(dispatched))

    def fake(args):
        with (raw / "t1.lock").open("a") as other:
            with pytest.raises(BlockingIOError):
                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
        dispatched.append(args)
        return 0

    monkeypatch.setattr(s.batch, "main", fake)
    assert s.main() == s.main() == 0
    assert dispatched == [[
        "--trials", "self_allies_everyone/data/study1/trials_conf_exploratory_k4.jsonl", "--study", "S1",
        "--stage", "confirmatory", "--run-name", "study1/confirmatory/exploratory_k4",
        "--model", "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free", "--samples", "1",
        "--pin", "unit", "--order", "unit-shuffle", "--layout", "nested", "--sweeps", "2",
        "--on-daily-quota", "wait", "--max-daily-pauses", "10", "--max-output-tokens", "8192",
        "--shuffle-seed", "123"]]


def test_missing_core_b_never_dispatches(raw, monkeypatch):
    monkeypatch.setattr(s, "verify_registration", lambda: None)
    monkeypatch.setattr(s, "verified_complete", lambda p: p != "core_b_k4")
    assert s.main() == 2


def test_changed_tag_or_design_stops_waiter(raw, monkeypatch):
    monkeypatch.setattr(s.subprocess, "check_output", lambda *a, **k: b"wrong")
    with pytest.raises(ValueError, match="registration"):
        s.main()
    monkeypatch.setattr(s.subprocess, "check_output", lambda *a, **k: s.COMMIT.encode())
    monkeypatch.setattr(s.subprocess, "run", lambda *a, **k: None)
    frozen = s.core.ROOT / "summary.json"
    frozen.write_text(json.dumps(dict(replication_model=s.MODEL)))
    monkeypatch.setattr(s.core, "FROZEN", frozen)
    (s.core.ROOT / "coord").mkdir()
    (s.core.ROOT / "coord/coder_log.md").write_text("unverified")
    with pytest.raises(ValueError, match="design"):
        s.main()


def test_untracked_resume_refused(raw):
    folder = s.core.directory(s.SUPPLEMENT, s.MODEL)
    folder.mkdir(parents=True)
    (folder / "calls.jsonl").write_text("{}\n")
    with pytest.raises(ValueError, match="Untracked"):
        s.verified_complete(s.SUPPLEMENT)


def test_resume_checks_seed_identity_key_and_hashes(raw, monkeypatch):
    part, model = s.SUPPLEMENT, s.MODEL
    path = s.core.design(part)
    path.parent.mkdir(parents=True)
    path.write_text("".join(json.dumps(dict(trial_id=i, messages=[dict(role="user", content=i)],
                                           matched_set_id="set")) + "\n" for i in ("a", "b")))
    monkeypatch.setitem(s.PLAN, part, (123, 2, s.core.digest(path)))
    folder = s.core.directory(part, model)
    folder.mkdir(parents=True)
    cfg = s.batch.RunConfig(f"study1/confirmatory/{part}/{folder.name}", [model],
                            s.batch.GenerationSettings(max_output_tokens=8192), 1, pin="unit")
    trial = s.batch.load_trials(path)[0]
    call = dict(requested_model=model, served_model=model, fallback_models=[], api_host="tinker.thinkingmachines.dev",
                model_version=model.split("/", 1)[1], prompt_sha256=trial.prompt_sha256)
    sample = dict(record_type="sample", key="a::0", trial_id="a", sample_index=0, status="malformed",
                  run_name=cfg.run_name, unit_id="set", cost_usd=0, worst_case_cost_usd=0, call=call,
                  earlier_calls=[], pinned_model=model, variant="free", settings_sha256=cfg.settings_sha256(), **call)
    journal = folder / "calls.jsonl"
    journal.write_text(json.dumps(sample) + "\n")
    choices = folder / "choices.csv"
    choices.write_text("fixture\n")
    run = dict(status="interrupted", dry_run=False, run_name=cfg.run_name, study="S1", stage="confirmatory",
               model=dict(requested=model, fallback_chain=[], api_hosts=["tinker.thinkingmachines.dev"]),
               trials=dict(sha256=s.core.digest(path), samples_planned=2), counts=dict(status={"malformed": 1}),
               settings=dict(**cfg.fingerprint(), settings_sha256=cfg.settings_sha256(), order="unit-shuffle",
                             shuffle_seed=123, layout="nested", sweeps=2), sessions=[dict(argv=s.arguments(part))],
               outputs=dict(raw_sha256=s.core.digest(journal), choices_sha256=s.core.digest(choices), unreadable_lines=[]))
    record = folder / "run_record.json"
    record.write_text(json.dumps(run))
    assert not s.verified_complete(part)
    for field, value in [("shuffle_seed", 23), ("settings_sha256", "changed")]:
        record.write_text(json.dumps(dict(run, settings={**run["settings"], field: value})))
        with pytest.raises(ValueError, match="settings"):
            s.verified_complete(part)
    record.write_text(json.dumps(run))
    journal.write_text("")
    with pytest.raises(ValueError, match="output"):
        s.verified_complete(part)
    for bad in [dict(sample, key="a::1"), dict(sample, pinned_model="paid"),
                dict(sample, call=dict(call, served_model="other"))]:
        journal.write_text(json.dumps(bad) + "\n")
        run["outputs"]["raw_sha256"] = s.core.digest(journal)
        record.write_text(json.dumps(run))
        with pytest.raises(ValueError):
            s.verified_complete(part)
