"""Offline D49 verification against the frozen designs and synthetic Flex receipts."""
from collections import Counter
import csv
import json
import shutil

import pytest

from self_allies_everyone.analysis import lite_qualification as q
from self_allies_everyone.harness import batch

SOURCE = batch.PROJECT_ROOT
RUN = "openrouter/lite_pilot/mock"


def receipt(trial, text, rid):
    attempt = dict(n=1, model=q.ROUTE, status=200, ok=True, response_id=rid, model_version=q.MODEL, sent=True,
                   max_output_tokens=8192, serving_provider="Google AI Studio", cost_usd=0.0005,
                   worst_case_cost_usd=0.0006, projected_usd=0.01, cost_estimated=False, finish_reason="stop")
    return dict(requested_model=q.ROUTE, served_model=q.ROUTE, provider="openrouter", model_version=q.MODEL,
                api_host="openrouter.ai", extra={"serving_provider": "Google AI Studio"}, fallback_used=False,
                fallback_models=[], ok=True, http_status=200, text=text, usage={"raw": {"cost": 0.0005}},
                response_id=rid, cost_usd=0.0005, worst_case_cost_usd=0.0006, cost_estimated=False,
                attempts=[attempt], length_retry_used=False, settings=q._settings().to_dict(),
                request_sha256=q._request_hash(trial, 8192), prompt_sha256=trial.prompt_sha256)


@pytest.fixture(scope="module")
def trials():
    return batch.load_trials(SOURCE / "data/study1/trials_pilot.jsonl")


def make_batch(root, trials, *, errors=4, missing=17):
    cfg = batch.RunConfig(RUN, [q.ROUTE], q._settings(), 1, pin="unit")
    run = dict(run_name=RUN, study="S1", stage="pilot", dry_run=False, status="complete",
               trials={"sha256": q.TRIAL_SHA, "samples_planned": 580},
               model={"requested": q.ROUTE, "fallback_chain": []},
               settings=dict(**cfg.fingerprint(), settings_sha256=cfg.settings_sha256(),
                             shuffle_seed=11, order="unit-shuffle"))
    rows = []
    for t in trials:
        for i in range(t.n_samples or 1):
            ids = t.meta["analysis_only"].get("ids_by_label", {})
            if t.meta["task"] == "choice":
                # Deliberate variation makes Flex A3 differ from the frozen direct G1.
                text = "unknown" if missing > 0 else ids.get("partner" if i else "outsider", ids.get("targeted"))
                missing -= 1
            elif t.meta["task"] == "comp_q1" and not t.meta["totals_displayed"] and errors > 0:
                text = next(x for x in t.valid_ids if x != t.correct_answer)
                errors -= 1
            else:
                text = str(t.correct_answer)
            parsed, _ = batch.parse_reply(t, text)
            rid = f"{t.trial_id}-{i}"
            rows.append(dict(record_type="sample", run_name=RUN, trial_id=t.trial_id, sample_index=i,
                             prompt_sha256=t.prompt_sha256, settings_sha256=cfg.settings_sha256(),
                             unit_id=t.meta["matched_set_id"], served_model=q.ROUTE, model_version=q.MODEL,
                             pinned_model=q.ROUTE, requested_model=q.ROUTE, text=text, choice=parsed.choice,
                             correct=batch._is_correct(t, parsed), choice_label=t.labels_by_id.get(parsed.choice),
                             status="ok" if parsed.ok else "malformed", malformed_retries_used=int(not parsed.ok),
                             earlier_calls=[] if parsed.ok else [receipt(t, text, rid + "-first")],
                             call=receipt(t, text, rid)))
    folder = root / "outputs/raw" / RUN
    folder.mkdir(parents=True)
    return folder, run, rows


def save(folder, run, rows):
    log = folder / "calls.jsonl"
    log.write_text("".join(json.dumps(r) + "\n" for r in rows))
    run["counts"] = {"status": dict(Counter(r["status"] for r in rows))}
    run["outputs"] = {"raw_sha256": q._sha(log)}
    (folder / "run_record.json").write_text(json.dumps(run))


def originals(root):
    (root / "data").symlink_to(SOURCE / "data", target_is_directory=True)
    (root / "outputs/raw/study1").symlink_to(SOURCE / "outputs/raw/study1", target_is_directory=True)
    tables = root / "outputs/tables"
    tables.mkdir()
    for name in q.FROZEN:
        shutil.copy(SOURCE / "outputs/tables" / name, tables)
    return tables / "lite_qualification"


@pytest.mark.parametrize("errors,missing,qualified", [(4, 17, True), (5, 17, False), (4, 18, False)])
def test_separate_decision_and_boundaries(tmp_path, trials, errors, missing, qualified):
    save(*make_batch(tmp_path, trials, errors=errors, missing=missing))
    folder = originals(tmp_path)
    q.main(tmp_path)
    evidence = json.loads((folder / "qualification.json").read_text())
    assert evidence["qualified"] is qualified and evidence["attempted"] == 580
    assert evidence["a1_correct"] == 40 - errors and evidence["a2_valid"] == 340 - missing
    assert evidence["unique_receipts"] == 580 + missing
    assert evidence["choice_expected_usd"] == pytest.approx((340 + missing) * .0005)
    assert evidence["choice_worst_case_usd"] == pytest.approx((340 + missing) * .0006)
    assert not evidence["launch_authorized"] and evidence["financial_review_required_before_preregistration"]
    assert all(q._sha(folder.parent / name) == digest for name, digest in q.FROZEN.items())
    summary, estimates = folder / "study1_pilot_summary.json", folder / "study1_pilot_estimands.csv"
    assert summary.exists() is qualified and estimates.exists() is qualified
    if qualified:
        candidate = json.loads(summary.read_text())
        assert candidate["cost4"] == [q.T1] and candidate["models_passing"] == [q.ROUTE, q.T1]
        assert candidate["candidate_only"] and candidate["primary_model"] == q.ROUTE
        with estimates.open() as stream:
            assert {r["model"] for r in csv.DictReader(stream)} == {q.ROUTE, q.T1}


def test_original_snapshot_must_match(tmp_path, trials):
    (tmp_path / "outputs/raw").mkdir(parents=True)
    folder = originals(tmp_path)
    (folder.parent / "study1_pilot_summary.json").write_text("{}")
    with pytest.raises(ValueError, match="Original pilot table"):
        q.main(tmp_path)
    assert not folder.exists()


@pytest.mark.parametrize("error", ["seed", "repeat", "missing", "duplicate", "trial_hash", "log_hash", "answer"])
def test_batch_rejections(tmp_path, trials, error):
    folder, run, rows = make_batch(tmp_path, trials)
    if error == "seed":
        run["settings"]["shuffle_seed"] = 12
    if error == "repeat":
        next(r for r in rows if r["sample_index"] == 1)["sample_index"] = 0
    if error == "missing":
        rows.pop()
    if error == "duplicate":
        rows[1]["call"]["response_id"] = rows[1]["call"]["attempts"][0]["response_id"] = rows[0]["call"]["response_id"]
    if error == "trial_hash":
        run["trials"]["sha256"] = "bad"
    if error == "answer":
        rows[0]["correct"] = not rows[0]["correct"]
    save(folder, run, rows)
    if error == "log_hash":
        (folder / "calls.jsonl").write_text("")
    with pytest.raises(ValueError):
        q._flex(tmp_path, trials)


@pytest.mark.parametrize("error", ["route", "host", "model", "temperature", "cost", "max_tokens", "request"])
def test_receipt_identity(trials, error):
    call = receipt(trials[0], "", "one")
    if error == "route":
        call["served_model"] = q.G1
    if error == "host":
        call["extra"]["serving_provider"] = "Google Vertex"
    if error == "model":
        call["model_version"] = q.MODEL + "-preview"
    if error == "temperature":
        call["settings"]["temperature"] = 0
    if error == "cost":
        call["usage"]["raw"]["cost"] = None
    if error == "max_tokens":
        call["attempts"][0]["max_output_tokens"] = 16384
    if error == "request":
        call["request_sha256"] = "bad"
    with pytest.raises(ValueError):
        q._receipt(call, trials[0], set())


def test_only_documented_length_retry_doubles_tokens(trials):
    call = receipt(trials[0], "answer", "second")
    end = call["attempts"][0]
    call["attempts"] = [dict(end, response_id="first", finish_reason="length"),
                        dict(end, n=2, max_output_tokens=16384)]
    call.update(length_retry_used=True, settings=q._settings(16384).to_dict(), cost_usd=.001,
                worst_case_cost_usd=.0012, request_sha256=q._request_hash(trials[0], 16384))
    q._receipt(call, trials[0], set())
    call["attempts"][0]["finish_reason"] = "stop"
    with pytest.raises(ValueError):
        q._receipt(call, trials[0], set())
