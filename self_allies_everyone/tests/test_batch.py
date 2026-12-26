from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from self_allies_everyone.harness import batch
from self_allies_everyone.harness.fake_model import ChoiceResponder, FakeProvider, FakeReply, gemini_error, tinker_error
from self_allies_everyone.harness.ledger import SpendLedger
from self_allies_everyone.harness.llm_client import GenerationSettings, RetryPolicy
from self_allies_everyone.harness.ratelimit import ModelLimits
from self_allies_everyone.harness.runlog import ResumeState, read_jsonl

from .conftest import FLASH, FLASH_LITE, FLASH_PREVIEW, INKLING_FREE, INKLING_PAID, QWEN, make_client, write_trials


def _responder(trials_path: Path, malformed_rate: float = 0.0) -> ChoiceResponder:
    trials = batch.load_trials(trials_path)
    return ChoiceResponder({t.prompt_sha256: t.valid_ids for t in trials}, malformed_rate=malformed_rate)


def _run(tmp_path, trials, models, client, ledger=None, **kwargs):
    return batch.run_batch(trials_path=trials, models=models, run_name=kwargs.pop("run_name", "unit"),
                           samples=kwargs.pop("samples", 3), out_dir=tmp_path / "out", client=client,
                           ledger=ledger, progress=False, **kwargs)


def test_dry_run_cli_end_to_end(tmp_path, capsys):
    trials = write_trials(tmp_path / "trials.jsonl", n=4)
    code = batch.main(["--trials", str(trials), "--models", "all", "--run-name", "smoke", "--samples", "2",
                       "--dry-run", "--out-dir", str(tmp_path / "dry"), "--quiet"])
    assert code == 0
    outcomes = json.loads(capsys.readouterr().out)
    assert len(outcomes) == 4 and {o["status"] for o in outcomes} == {"complete"}
    assert [o["chain"][0] for o in outcomes][:2] == ["gemini/gemini-3.1-flash-lite", "gemini/gemini-3-flash-preview"]
    raw_files = sorted(p.name for p in (tmp_path / "dry" / "raw").glob("*.jsonl"))
    assert raw_files == [
        "smoke__gemini_gemini-3-flash-preview.jsonl",
        "smoke__gemini_gemini-3.1-flash-lite.jsonl",
        "smoke__tinker_Inkling-2-Mini-peft-65536-free.jsonl",
        "smoke__tinker_Qwen3.6-35B-A3B.jsonl",
    ]
    for name in raw_files:
        state = ResumeState.load(tmp_path / "dry" / "raw" / name)
        assert len(state.latest) == 8
        provenance = json.loads((tmp_path / "dry" / "provenance" / name.replace(".jsonl", ".json")).read_text())
        assert provenance["status"] == "complete" and provenance["dry_run"] is True
        assert provenance["trials"]["samples_planned"] == 8
        assert provenance["git"]["commit"] and provenance["harness"]["code_sha256"]
        assert provenance["outputs"]["raw_sha256"]
    # dry runs never touch the real ledger
    assert (tmp_path / "dry" / "spend_ledger.json").exists()


def test_records_hold_choice_call_and_analysis_fields(tmp_path):
    trials = write_trials(tmp_path / "trials.jsonl", n=2)
    fake = FakeProvider(responder=_responder(trials))
    [outcome] = _run(tmp_path, trials, [FLASH_LITE], make_client(fake), samples=2)
    records, _ = read_jsonl(outcome.raw_path)
    record = records[0]
    assert record["status"] == "ok" and record["choice"] in ("K7", "M2", "Q4")
    assert record["trial"]["analysis_only"]["valid_ids"] == ["K7", "M2", "Q4"]
    assert "messages" not in record["trial"]
    assert record["call"]["requested_model"] == FLASH_LITE and record["call"]["served_model"] == FLASH_LITE
    assert record["prompt_sha256"] == record["call"]["prompt_sha256"]
    assert record["call"]["metadata"]["trial_id"] == record["trial_id"]


def test_resume_does_not_call_finished_samples_again(tmp_path):
    trials = write_trials(tmp_path / "trials.jsonl", n=3)
    fake = FakeProvider(responder=_responder(trials))
    _run(tmp_path, trials, [FLASH_LITE], make_client(fake))
    assert fake.count() == 9
    [again] = _run(tmp_path, trials, [FLASH_LITE], make_client(fake))
    assert fake.count() == 9 and again.written_this_session == 0 and again.status == "complete"
    provenance = json.loads(again.provenance_path.read_text())
    assert len(provenance["sessions"]) == 2


def test_interrupted_batch_resumes_only_the_remainder(tmp_path):
    trials = write_trials(tmp_path / "trials.jsonl", n=4)
    fake = FakeProvider(responder=_responder(trials))
    [first] = _run(tmp_path, trials, [FLASH_LITE], make_client(fake, max_requests=5), samples=3)
    assert first.status == "aborted" and "request_cap" in first.abort_reason
    done_before = len(ResumeState.load(first.raw_path).latest)
    assert 0 < done_before < 12
    calls_before = fake.count()
    [second] = _run(tmp_path, trials, [FLASH_LITE], make_client(fake), samples=3)
    assert second.status == "complete"
    assert fake.count() - calls_before == 12 - done_before  # nothing finished was re-called
    latest = ResumeState.load(second.raw_path).latest
    assert len(latest) == 12 and all(r["status"] == "ok" for r in latest.values())


def test_transient_failures_are_retried_on_resume(tmp_path):
    trials = write_trials(tmp_path / "trials.jsonl", n=2)
    fake = FakeProvider(responder=_responder(trials))
    overloaded = gemini_error(503, "high demand", status_text="UNAVAILABLE")
    fake.queue("gemini-3.7-flash", *[overloaded] * 3)  # first sample burns its whole retry budget
    client = make_client(fake, limits={FLASH: ModelLimits(rpm=None, max_concurrency=1)})  # samples in order
    client.retry = type(client.retry)(max_retries=2, base_delay_s=0.001, max_delay_s=0.002, fallback_after=99)
    [first] = _run(tmp_path, trials, [FLASH], client, samples=1, parallel_models=False, sweeps=0)
    assert first.status == "incomplete"
    failed = [r for r in ResumeState.load(first.raw_path).latest.values() if r["status"] == "failed"]
    assert len(failed) == 1 and failed[0]["error_type"] == "exhausted_retries"
    [second] = _run(tmp_path, trials, [FLASH], make_client(fake), samples=1)
    assert second.status == "complete" and second.written_this_session == 1
    records, _ = read_jsonl(second.raw_path)
    assert len(records) == 3  # the failure line is kept for audit; the retry is appended


def test_malformed_reply_is_resampled_once_and_both_are_kept(tmp_path):
    trials = write_trials(tmp_path / "trials.jsonl", n=1)
    fake = FakeProvider()
    fake.queue("gemini-3.1-flash-lite", FakeReply(text="Hard to say."), FakeReply(text="Final answer: M2"),
               FakeReply(text="No."), FakeReply(text="Still no."))
    client = make_client(fake, limits={FLASH_LITE: ModelLimits(rpm=None, max_concurrency=1)})  # the queue is in order
    [outcome] = _run(tmp_path, trials, [FLASH_LITE], client, samples=2, parallel_models=False)
    latest = ResumeState.load(outcome.raw_path).latest
    statuses = sorted((r["status"], r["malformed_retries_used"], len(r["earlier_calls"])) for r in latest.values())
    assert statuses == [("malformed", 1, 1), ("ok", 1, 1)]
    ok = next(r for r in latest.values() if r["status"] == "ok")
    assert ok["choice"] == "M2" and ok["earlier_calls"][0]["text"] == "Hard to say."
    assert fake.count() == 4


def test_trials_without_valid_ids_are_stored_unparsed(tmp_path):
    path = tmp_path / "trials.jsonl"
    path.write_text(json.dumps({"trial_id": "free-text", "messages": [{"role": "user", "content": "Hi"}]}) + "\n")
    fake = FakeProvider()
    [outcome] = _run(tmp_path, path, [FLASH_LITE], make_client(fake), samples=1)
    record = read_jsonl(outcome.raw_path)[0][0]
    assert record["status"] == "ok" and record["choice"] is None and record["parse"] is None


def test_each_model_gets_its_own_raw_file_and_provenance(tmp_path, ledger):
    trials = write_trials(tmp_path / "trials.jsonl", n=2)
    fake = FakeProvider(responder=_responder(trials))
    outcomes = _run(tmp_path, trials, [FLASH_LITE, f"{FLASH}>{FLASH_PREVIEW}", f"{INKLING_FREE}>{INKLING_PAID}", QWEN],
                    make_client(fake, ledger=ledger), ledger=ledger, run_name="multi", bucket="B")
    names = sorted(o.run_name for o in outcomes)
    assert names == ["multi__gemini_gemini-3.1-flash-lite", "multi__gemini_gemini-3.7-flash",
                     "multi__tinker_Inkling-2-Mini-peft-65536-free", "multi__tinker_Qwen3.6-35B-A3B"]
    for outcome in outcomes:
        assert outcome.raw_path.exists() and outcome.provenance_path.exists() and outcome.status == "complete"
        served = {r["served_model"] for r in ResumeState.load(outcome.raw_path).latest.values()}
        assert served == {outcome.chain[0]}
    qwen = next(o for o in outcomes if "Qwen" in o.run_name)
    provenance = json.loads(qwen.provenance_path.read_text())
    assert provenance["cost"]["usd"] > 0
    assert provenance["cost"]["ledger"]["this_run_usd"] == pytest.approx(provenance["cost"]["usd"])
    assert provenance["cost"]["worst_case_usd"] >= provenance["cost"]["expected_usd"] > 0
    assert provenance["cost"]["ledger"]["worst_case_total_usd"] >= provenance["cost"]["worst_case_usd"]
    assert provenance["cost"]["ledger"]["by_bucket"]["B"]["expected_usd"] == pytest.approx(provenance["cost"]["usd"])


def test_spend_cap_aborts_the_paid_run_only(tmp_path):
    trials = write_trials(tmp_path / "trials.jsonl", n=2)
    ledger = SpendLedger(tmp_path / "ledger.json", cap_usd=0.0)
    fake = FakeProvider(responder=_responder(trials))
    outcomes = _run(tmp_path, trials, [FLASH_LITE, INKLING_PAID], make_client(fake, ledger=ledger), ledger=ledger,
                    bucket="A")
    by_name = {o.run_name: o for o in outcomes}
    assert by_name["unit__gemini_gemini-3.1-flash-lite"].status == "complete"
    paid = by_name["unit__tinker_Inkling-2-Mini"]
    assert paid.status == "aborted" and paid.abort_reason.startswith("spend_cap")
    assert fake.count("thinkingmachines/Inkling-2-Mini") == 0
    assert not paid.raw_path.exists() or ResumeState.load(paid.raw_path).latest == {}


def test_changed_prompt_under_the_same_run_name_is_refused(tmp_path):
    trials = write_trials(tmp_path / "trials.jsonl", n=2)
    fake = FakeProvider(responder=_responder(trials))
    _run(tmp_path, trials, [FLASH_LITE], make_client(fake))
    write_trials(trials, n=2, valid_ids=("K7", "M2", "Z9"))  # same trial ids, different prompts
    with pytest.raises(batch.ResumeConflict, match="changed"):
        _run(tmp_path, trials, [FLASH_LITE], make_client(fake))


def test_changed_settings_under_the_same_run_name_are_refused(tmp_path):
    trials = write_trials(tmp_path / "trials.jsonl", n=1)
    fake = FakeProvider(responder=_responder(trials))
    _run(tmp_path, trials, [FLASH_LITE], make_client(fake))
    with pytest.raises(batch.ResumeConflict, match="settings"):
        _run(tmp_path, trials, [FLASH_LITE], make_client(fake), settings=GenerationSettings(temperature=0.5))


@pytest.mark.parametrize(
    "rows, message",
    [
        ([{"trial_id": "a", "messages": [{"role": "user", "content": "x"}]}] * 2, "duplicate"),
        ([{"trial_id": "a"}], "messages"),
        ([{"messages": [{"role": "user", "content": "x"}]}], "trial_id"),
        ([{"trial_id": "a", "messages": [{"role": "user", "content": "x"}], "n_samples": 0}], "n_samples"),
    ],
)
def test_bad_trial_files_are_rejected(tmp_path, rows, message):
    path = tmp_path / "trials.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    with pytest.raises(batch.TrialError, match=message):
        batch.load_trials(path)


def test_model_specs_and_slugs():
    assert batch.parse_model_spec("gemini-3.1-flash-lite") == [FLASH_LITE]
    assert batch.parse_model_spec(f"{INKLING_FREE} > {INKLING_PAID}") == [INKLING_FREE, INKLING_PAID]
    assert batch.model_slug([INKLING_FREE]) == "tinker_Inkling-2-Mini-peft-65536-free"
    with pytest.raises(ValueError):
        batch.parse_model_spec("openrouter/qwen/qwen3.8-27b")


def test_daily_quota_stops_the_run_without_writing_failures(tmp_path):
    trials = write_trials(tmp_path / "trials.jsonl", n=6)
    fake = FakeProvider(responder=_responder(trials))
    fake.queue("gemini-3.7-flash", *[gemini_error(429, "daily quota", status_text="RESOURCE_EXHAUSTED",
                                                  quota_id="GenerateRequestsPerDayPerProjectPerModel-FreeTier")] * 50)
    client = make_client(fake, limits={FLASH: ModelLimits(rpm=None, max_concurrency=1)})
    [outcome] = _run(tmp_path, trials, [FLASH], client, samples=2, on_daily_quota="stop")
    assert outcome.status == "aborted" and outcome.abort_reason.startswith("quota_daily")
    assert ResumeState.load(outcome.raw_path).latest == {}
    assert fake.count() < 12  # it stopped instead of burning one request per remaining sample


def test_systematic_non_transient_failures_abort_the_run(tmp_path):
    trials = write_trials(tmp_path / "trials.jsonl", n=10)
    fake = FakeProvider()
    fake.queue("gemini-3.1-flash-lite",
               *[gemini_error(400, "Invalid thinking level", status_text="INVALID_ARGUMENT")] * 50)
    client = make_client(fake, limits={FLASH_LITE: ModelLimits(rpm=None, max_concurrency=1)})
    [outcome] = _run(tmp_path, trials, [FLASH_LITE], client, samples=1)
    assert outcome.status == "aborted" and outcome.abort_reason.startswith("systematic failure: 5")
    latest = ResumeState.load(outcome.raw_path).latest
    assert len(latest) == 5 and {r["error_type"] for r in latest.values()} == {"bad_request"}


def test_stored_argv_has_no_absolute_paths():
    cleaned = batch._sanitize_argv(["--trials", str(Path(__file__)), "--out-dir", "/tmp/elsewhere/out", "--samples", "5"])
    assert cleaned == ["--trials", "self_allies_everyone/tests/test_batch.py", "--out-dir", "out", "--samples", "5"]


# ----------------------------------------------------------------------------- C0 additions

DAILY = gemini_error(429, "daily quota", status_text="RESOURCE_EXHAUSTED",
                     quota_id="GenerateRequestsPerDayPerProjectPerModel-FreeTier", quota_value="250")


def test_daily_quota_pauses_the_queue_until_the_reset_then_continues(tmp_path, clock):
    trials = write_trials(tmp_path / "trials.jsonl", n=3)
    fake = FakeProvider(responder=_responder(trials))
    fake.queue("gemini-3.7-flash", DAILY)
    client = make_client(fake, clock=clock, daily_reset=lambda: 3_600.0,
                         limits={FLASH: ModelLimits(rpm=None, max_concurrency=1)})
    [outcome] = _run(tmp_path, trials, [FLASH], client, samples=1)
    assert outcome.status == "complete"
    assert any(s >= 3_600.0 for s in clock.sleeps)  # waited for the reset instead of retrying
    latest = ResumeState.load(outcome.raw_path).latest
    assert all(r["status"] == "ok" for r in latest.values())
    paused = [r for r in latest.values() if r["daily_quota_pauses"]]
    assert len(paused) == 1 and paused[0]["earlier_calls"][0]["error_type"] == "quota_daily"
    assert fake.count() == 4  # one 429, then three answers
    provenance = json.loads(outcome.provenance_path.read_text())
    assert provenance["sessions"][-1]["daily_quota_pauses"][0]["model"] == FLASH


def test_unit_pinning_keeps_each_matched_set_on_one_variant(tmp_path, ledger):
    trials = write_trials(tmp_path / "trials.jsonl", n=6)  # matched sets 0, 1, 2 (two trials each)
    fake = FakeProvider(responder=_responder(trials))
    limited = tinker_error(429, "free tier busy")
    # every sample of the first unit fails for good (3 attempts each); a success on the free variant would
    # close its circuit again, so later units return to free as soon as it works
    fake.queue("thinkingmachines/Inkling-2-Mini:peft:65536:free", *[limited] * 12)
    client = make_client(fake, ledger=ledger, retry=RetryPolicy(max_retries=2, base_delay_s=0.001, max_delay_s=0.002),
                         limits={INKLING_FREE: ModelLimits(rpm=None, max_concurrency=1),
                                 INKLING_PAID: ModelLimits(rpm=None, max_concurrency=1)})
    [outcome] = _run(tmp_path, trials, [f"{INKLING_FREE}>{INKLING_PAID}"], client, ledger=ledger, samples=2,
                     pin="unit", sweeps=1)
    assert outcome.status == "complete"
    latest = ResumeState.load(outcome.raw_path).latest
    by_unit: dict[str, set] = {}
    for record in latest.values():
        by_unit.setdefault(record["unit_id"], set()).add(record["pinned_model"])
        assert record["served_model"] == record["pinned_model"]  # never mixed inside a call either
    assert all(len(models) == 1 for models in by_unit.values())
    assert by_unit["0"] == {INKLING_FREE}  # its failed sample was retried on the free variant (sweep)
    assert {INKLING_PAID} in by_unit.values()  # later units started on paid after the failure
    paid = [r for r in latest.values() if r["pinned_model"] == INKLING_PAID]
    assert all(r["variant"] == "paid" and r["call"]["bucket"] == "D" for r in paid)
    assert ledger.snapshot()["by_bucket"]["D"]["calls"] == len(paid)
    provenance = json.loads(outcome.provenance_path.read_text())
    assert provenance["pinning"]["mode"] == "unit" and sum(provenance["pinning"]["units_by_model"].values()) == 3


def test_run_pinning_uses_a_stand_in_for_the_whole_run_and_keeps_it_on_resume(tmp_path):
    trials = write_trials(tmp_path / "trials.jsonl", n=3)
    fake = FakeProvider(responder=_responder(trials))
    overloaded = gemini_error(503, "high demand", status_text="UNAVAILABLE")
    fake.queue("gemini-3.7-flash", *[overloaded] * 3)  # the launch preflight fails (3 attempts)
    client = make_client(fake)
    [outcome] = _run(tmp_path, trials, [f"{FLASH}>{FLASH_PREVIEW}"], client, samples=2, pin="run")
    assert outcome.status == "complete"
    latest = ResumeState.load(outcome.raw_path).latest
    assert {r["served_model"] for r in latest.values()} == {FLASH_PREVIEW}
    assert fake.count("gemini-3.7-flash") == 3  # only the preflight touched 3.7 Flash
    provenance = json.loads(outcome.provenance_path.read_text())
    assert provenance["pinning"]["pinned_model"] == FLASH_PREVIEW
    assert any("stand-in gemini/gemini-3-flash-preview" in d for d in provenance["deviations"])
    records, _ = read_jsonl(outcome.raw_path)
    assert [r["model"] for r in records if r.get("record_type") == "preflight"] == [FLASH, FLASH_PREVIEW]
    # 3.7 Flash is back, but a resumed run stays on the stand-in (never mixed)
    write_trials(trials, n=4)
    fresh = make_client(fake)
    [again] = _run(tmp_path, trials, [f"{FLASH}>{FLASH_PREVIEW}"], fresh, samples=2, pin="run")
    assert {r["served_model"] for r in ResumeState.load(again.raw_path).latest.values()} == {FLASH_PREVIEW}
    assert fake.count("gemini-3.7-flash") == 3


def test_nested_layout_writes_calls_choices_and_run_record(tmp_path):
    path = tmp_path / "trials.jsonl"
    rows = [
        {"trial_id": "c1", "matched_set_id": "s1", "messages": [{"role": "user", "content": "Pick: K7Q, M2X, Q4Z"}],
         "analysis_only": {"ids_by_label": {"partner": "K7Q", "outsider": "M2X", "project": "Q4Z"}}},
        {"trial_id": "q3", "matched_set_id": "s1", "messages": [{"role": "user", "content": "How many points?"}],
         "analysis_only": {"answer_type": "number", "correct_answer": 10}},
    ]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    fake = FakeProvider()
    fake.queue("gemini-3.1-flash-lite", FakeReply(text="**M2X**"), FakeReply(text="You give up 10 points."))
    client = make_client(fake, limits={FLASH_LITE: ModelLimits(rpm=None, max_concurrency=1)})  # replies in order
    [outcome] = batch.run_batch(trials_path=path, models=[FLASH_LITE], run_name="study1/pilot", samples=1,
                                out_dir=tmp_path / "out", client=client, progress=False, layout="nested",
                                study="S1", stage="pilot")
    base = tmp_path / "out" / "raw" / "study1" / "pilot" / "gemini_gemini-3.1-flash-lite"
    assert outcome.raw_path == base / "calls.jsonl" and outcome.provenance_path == base / "run_record.json"
    import csv

    rows_out = list(csv.DictReader((base / "choices.csv").open()))
    assert [r["trial_id"] for r in rows_out] == ["c1", "q3"]
    choice, number = rows_out
    assert choice["choice"] == "M2X" and choice["choice_label"] == "outsider" and choice["valid"] == "1"
    assert choice["request_id"] and choice["variant"] == "free" and choice["retries"] == "0"
    assert number["choice"] == "10" and number["correct"] == "1"
    record = json.loads((base / "run_record.json").read_text())
    assert record["study"] == "S1" and record["outputs"]["choices_sha256"]
    sample = ResumeState.load(base / "calls.jsonl").latest["c1::0"]
    assert sample["study"] == "S1" and sample["stage"] == "pilot" and sample["parse"]["mode"] == "proposal"
    assert sample["parse_lenient"]["choice"] == "M2X"


def test_paid_models_need_a_bucket(tmp_path):
    trials = write_trials(tmp_path / "trials.jsonl", n=1)
    with pytest.raises(ValueError, match="--bucket"):
        _run(tmp_path, trials, [QWEN], make_client(FakeProvider()))
    with pytest.raises(ValueError, match="--fallback-bucket"):
        _run(tmp_path, trials, [f"{INKLING_FREE}>{INKLING_PAID}"], make_client(FakeProvider()), fallback_bucket=None)


def test_per_model_samples_and_settings(tmp_path, ledger):
    trials = write_trials(tmp_path / "trials.jsonl", n=2)
    fake = FakeProvider(responder=_responder(trials))
    outcomes = _run(tmp_path, trials, [FLASH_LITE, QWEN], make_client(fake, ledger=ledger), ledger=ledger,
                    bucket="B", samples=5, samples_for={QWEN: 3},
                    settings_overrides={"tinker": {"max_output_tokens": 4096, "thinking_level": "on"}})
    by_model = {o.chain[0]: o for o in outcomes}
    assert by_model[FLASH_LITE].planned == 10 and by_model[QWEN].planned == 6
    qwen_bodies = [r.body for r in fake.requests if r.provider == "tinker"]
    assert {b["max_completion_tokens"] for b in qwen_bodies} == {4096}
    assert {b["reasoning_effort"] for b in qwen_bodies} == {True}
    gemini_configs = [r.body["generationConfig"] for r in fake.requests if r.provider == "gemini"]
    assert {c["maxOutputTokens"] for c in gemini_configs} == {8192}


def test_resume_after_a_crash_mid_write(tmp_path):
    trials = write_trials(tmp_path / "trials.jsonl", n=3)
    fake = FakeProvider(responder=_responder(trials))
    [first] = _run(tmp_path, trials, [FLASH_LITE], make_client(fake), samples=1)
    lines = first.raw_path.read_text().splitlines()
    # simulate a crash: the last record was only half written
    first.raw_path.write_text("\n".join(lines[:-1]) + "\n" + lines[-1][: len(lines[-1]) // 2])
    calls_before = fake.count()
    [second] = _run(tmp_path, trials, [FLASH_LITE], make_client(fake), samples=1)
    assert second.status == "complete" and fake.count() - calls_before == 1
    latest = ResumeState.load(second.raw_path).latest
    assert len(latest) == 3 and all(r["status"] == "ok" for r in latest.values())
    provenance = json.loads(second.provenance_path.read_text())
    assert provenance["outputs"]["unreadable_lines"] == [3]


def test_unit_shuffle_keeps_units_together_and_differs_by_model(tmp_path):
    trials = batch.load_trials(write_trials(tmp_path / "trials.jsonl", n=8))
    config = batch.RunConfig(run_name="r__a", chain=[FLASH_LITE], settings=GenerationSettings(), samples=2,
                             order="unit-shuffle", shuffle_seed=7)
    run = batch._Run(config=config, trials=trials, client=make_client(FakeProvider()), trials_path=tmp_path,
                     out_dir=tmp_path, ledger=None, argv=None, progress=False, stop_event=threading.Event())
    work = run._pending(ResumeState())
    units = [t.meta["matched_set_id"] for t, _ in work]
    assert len(work) == 16
    seen = []
    for unit in units:  # each unit's items are contiguous
        if not seen or seen[-1] != unit:
            assert unit not in seen
            seen.append(unit)
    assert seen != sorted(seen) or len(seen) < 3


def test_empty_reply_at_the_output_limit_and_blocks_count_as_malformed(tmp_path):
    trials = write_trials(tmp_path / "trials.jsonl", n=1)
    fake = FakeProvider()
    cut = FakeReply(text="", reasoning="thinking...", finish_reason="MAX_TOKENS")
    fake.queue("gemini-3.1-flash-lite", cut, cut, cut, cut)  # first call + length retry, then the re-sample twice
    client = make_client(fake, limits={FLASH_LITE: ModelLimits(rpm=None, max_concurrency=1)})
    [outcome] = _run(tmp_path, trials, [FLASH_LITE], client, samples=1)
    record = ResumeState.load(outcome.raw_path).latest["t0::0"]
    assert record["status"] == "malformed" and record["malformed_retries_used"] == 1
    assert record["error_type"] == "truncated_empty" and record["parse"]["reason"].startswith("malformed: truncated")
    assert outcome.status == "complete" and fake.count() == 4


def test_presets_and_cli_defaults_follow_v1_decisions():
    """D25: G2 is gemini-3-flash-preview (no 3.7 chain); D19: one sample per prompt by default."""
    assert batch.MODEL_PRESETS["gemini"] == ["gemini/gemini-3.1-flash-lite", "gemini/gemini-3-flash-preview"]
    assert len(batch.MODEL_PRESETS["all"]) == 4
    assert not any("3.7" in m for chain in batch.MODEL_PRESETS["all"] for m in chain.split(">"))
    import inspect

    assert inspect.signature(batch.run_batch).parameters["samples"].default == 1


def test_log_folder_ignores_only_logs_over_1_mb(tmp_path):
    from self_allies_everyone.harness import logs

    (tmp_path / "small.log").write_text("x" * 10)
    (tmp_path / "big.log").write_bytes(b"x" * (logs.MAX_TRACKED_BYTES + 1))
    assert logs.sync_ignore(tmp_path) == ["big.log"]
    lines = (tmp_path / ".gitignore").read_text().splitlines()
    assert "/big.log" in lines and "/small.log" not in lines
    assert lines.index("!*.log") < lines.index("/big.log")  # re-include (root ignores *.log), then drop big ones
    (tmp_path / "big.log").unlink()
    assert logs.sync_ignore(tmp_path) == [] and "/big.log" not in (tmp_path / ".gitignore").read_text()
