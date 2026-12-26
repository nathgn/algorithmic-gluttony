"""Offline W4 scheduling and checkpoint tests."""
from dataclasses import replace
import fcntl
import json

import pytest

from self_allies_everyone.harness import w4_inkling as w


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    root = tmp_path / "self_allies_everyone"
    raw = root / "outputs/raw/study1/confirmatory"
    raw.mkdir(parents=True)
    monkeypatch.setattr(w.core, "ROOT", root)
    monkeypatch.setattr(w.core, "RAW", raw)
    monkeypatch.setattr(w.batch, "main", lambda args: pytest.fail("Unexpected dispatch"))
    monkeypatch.setattr(w.t1, "verify_registration", lambda: None)
    return root


def test_registration_and_closed_snapshot_required(workspace, monkeypatch):
    monkeypatch.setattr(w.t1, "verified_complete", lambda part: part != w.t1.SUPPLEMENT)
    with pytest.raises(ValueError, match="Pending"):
        w.main()
    monkeypatch.setattr(w.t1, "verified_complete", lambda part: True)
    manifest = workspace / "outputs/tables/study1_close/manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('{"sha256": {"file": "wrong"}}')
    with pytest.raises(ValueError, match="snapshot"):
        w.main()
    monkeypatch.setattr(w, "CLOSE", w.core.digest(manifest))
    (workspace / "file").write_text("data")
    with pytest.raises(ValueError, match="source"):
        w.main()


def test_one_lock_in_order_free_only_skip_on_resume(workspace, monkeypatch):
    events = []
    monkeypatch.setattr(w, "check_close", lambda: events.append("closed"))
    monkeypatch.setattr(w, "check_probe", lambda: events.append("eligible"))
    monkeypatch.setattr(w, "complete", lambda job: job.name in events)

    def run(args):
        parsed = w.batch.build_parser().parse_args(args)
        assert parsed.model == ["tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free"]
        assert parsed.pin == "unit" and parsed.order == "unit-shuffle"
        assert parsed.shuffle_seed == {"S1": 126, "S4": 145}[parsed.study]
        assert parsed.bucket == {"S1": None, "S4": "C"}[parsed.study]
        with (w.core.RAW / "t1.lock").open("a") as handle, pytest.raises(BlockingIOError):
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        events.append(parsed.run_name)
        return 0

    monkeypatch.setattr(w.batch, "main", run)
    assert w.main() == w.main() == 0
    assert events == ["closed", "study1/confirmatory/core_c_k4", "eligible", "study4/costgrid",
                      "closed", "eligible"]


@pytest.mark.parametrize("code", [0, 130])
def test_incomplete_or_interrupted_stretch_blocks_grid(workspace, monkeypatch, code):
    monkeypatch.setattr(w, "check_close", lambda: None)
    monkeypatch.setattr(w, "complete", lambda job: False)
    monkeypatch.setattr(w, "check_probe", lambda: pytest.fail("Grid started early"))
    monkeypatch.setattr(w.batch, "main", lambda args: code)
    assert w.main() == (code or 2)


def test_checkpoint_identity_and_output(workspace):
    job = w.PLAN[1]
    path = workspace / job.design
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(dict(trial_id="a", messages=[dict(role="user", content="a")],
                                    matched_set_id="m")) + "\n")
    job = replace(job, count=1, sha=w.core.digest(path))
    assert not w.complete(job)
    folder, model = job.directory, w.t1.MODEL
    folder.mkdir(parents=True)
    cfg = w.batch.RunConfig(f"{job.name}/{folder.name}", [model],
                            w.batch.GenerationSettings(max_output_tokens=8192), 1, pin="unit")
    call = dict(requested_model=model, served_model=model, fallback_models=[], api_host="tinker.thinkingmachines.dev",
                model_version=model.split("/", 1)[1], prompt_sha256=w.batch.load_trials(path)[0].prompt_sha256)
    sample = dict(record_type="sample", key="a::0", trial_id="a", sample_index=0, status="ok",
                  run_name=cfg.run_name, unit_id="m", cost_usd=0, worst_case_cost_usd=0, call=call,
                  earlier_calls=[], pinned_model=model, variant="free", settings_sha256=cfg.settings_sha256(), **call)
    journal, choices = folder / "calls.jsonl", folder / "choices.csv"
    journal.write_text(json.dumps(sample) + "\n")
    choices.write_text("fixture\n")
    with pytest.raises(ValueError, match="Untracked"):
        w.complete(job)
    run = dict(status="complete", dry_run=False, run_name=cfg.run_name, study="S4", stage="costgrid",
               model=dict(requested=model, fallback_chain=[], api_hosts=["tinker.thinkingmachines.dev"]),
               trials=dict(sha256=job.sha, samples_planned=1), counts=dict(status={"ok": 1}),
               settings=dict(**cfg.fingerprint(), settings_sha256=cfg.settings_sha256(), shuffle_seed=job.seed),
               sessions=[dict(argv=job.args())],
               outputs=dict(raw_sha256=w.core.digest(journal), choices_sha256=w.core.digest(choices), unreadable_lines=[]))
    record = folder / "run_record.json"
    record.write_text(json.dumps(run))
    assert w.complete(job)
    journal.write_text(json.dumps(sample) + "\n" + json.dumps(sample) + "\n")
    with pytest.raises(ValueError, match="checkpoint"):
        w.complete(job)
    run["outputs"]["raw_sha256"] = w.core.digest(journal)
    record.write_text(json.dumps(run))
    with pytest.raises(ValueError, match="repeated"):
        w.complete(job)
