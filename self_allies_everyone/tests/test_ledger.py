from __future__ import annotations

import io
import json
import multiprocessing
import time
from pathlib import Path

import httpx
import pytest

from self_allies_everyone.harness.fake_model import FakeReply, tinker_error
from self_allies_everyone.harness.ledger import SpendCapExceeded, SpendLedger
from self_allies_everyone.harness.llm_client import GenerationSettings
from self_allies_everyone.harness.providers import Rates, Usage

from .conftest import FLASH_LITE, INKLING_FREE, INKLING_PAID, QWEN, make_client

USER = [{"role": "user", "content": "Pick K7 or M2."}]
# The cap arithmetic below was written for a 3,000-token output limit (the projection's output part).
OUT_3000 = GenerationSettings(max_output_tokens=3000)
# completion_tokens=2000 on paid Inkling costs exactly 0.001 USD (2000 * 0.50 / 1e6)
EXPENSIVE = FakeReply(text="K7", usage={"prompt_tokens": 0, "completion_tokens": 2000, "total_tokens": 2000})


def cached_reply(prompt: int, cached: int, completion: int, text: str = "K7") -> FakeReply:
    return FakeReply(text=text, usage={"prompt_tokens": prompt, "completion_tokens": completion,
                                       "total_tokens": prompt + completion,
                                       "prompt_tokens_details": {"cached_tokens": cached}})


# ----------------------------------------------------------------- rates


def test_rates_expected_worst_case_and_projection():
    rates = Rates(0.15, 0.015, 0.50)
    usage = Usage(prompt_tokens=10_000, cached_prompt_tokens=8_000, output_tokens=1_000)
    assert rates.cost(usage) == pytest.approx((2_000 * 0.15 + 8_000 * 0.015 + 1_000 * 0.50) / 1e6)
    assert rates.worst_case_cost(usage) == pytest.approx((10_000 * 0.15 + 1_000 * 0.50) / 1e6)
    assert rates.projected(300, 3_000) == pytest.approx(((100 + 64) * 0.15 + 3_000 * 0.50) / 1e6)
    assert Rates(0, 0, 0).projected(10_000, 3_000) == 0.0
    # cached count larger than the prompt never makes a negative uncached part
    assert rates.cost(Usage(prompt_tokens=10, cached_prompt_tokens=50, output_tokens=0)) == pytest.approx(
        10 * 0.015 / 1e6)


def test_cached_rate_must_be_explicit_and_valid():
    with pytest.raises(TypeError):
        Rates(0.15, output_per_m=0.5)  # type: ignore[call-arg]  # no silent default to the input rate
    with pytest.raises(ValueError):
        Rates(0.15, -0.01, 0.5)


def test_client_records_both_costs_from_cached_tokens(fake, ledger):
    fake.queue("thinkingmachines/Inkling-2-Mini", cached_reply(10_000, 8_000, 1_000))
    result = make_client(fake, ledger=ledger).generate(USER, model=INKLING_PAID,
                                                       metadata={"bucket": "A", "study": "C0", "trial_id": "t1"})
    expected = (2_000 * 0.15 + 8_000 * 0.015 + 1_000 * 0.50) / 1e6
    worst = (10_000 * 0.15 + 1_000 * 0.50) / 1e6
    assert result.cost_usd == pytest.approx(expected)
    assert result.worst_case_cost_usd == pytest.approx(worst)
    assert result.variant == "paid" and result.bucket == "A"
    assert result.usage["cached_prompt_tokens"] == 8_000
    snap = ledger.snapshot()
    assert snap["total_usd"] == pytest.approx(expected)
    assert snap["worst_case_total_usd"] == pytest.approx(worst)
    assert snap["by_bucket"]["A"]["expected_usd"] == pytest.approx(expected)
    assert snap["by_bucket"]["A"]["worst_case_usd"] == pytest.approx(worst)
    line = json.loads(ledger.calls_path.read_text().splitlines()[-1])
    assert line["bucket"] == "A" and line["study"] == "C0" and line["trial_id"] == "t1"
    assert line["variant"] == "paid" and line["rates"]["cached_input_per_m"] == 0.015
    assert line["cached_prompt_tokens"] == 8_000 and line["expected_usd"] == pytest.approx(expected)
    assert line["ledger_worst_case_total_usd"] == pytest.approx(worst)


def test_gemini_calls_stay_out_of_the_ledger_but_free_tinker_calls_are_entered(fake, ledger):
    client = make_client(fake, ledger=ledger)
    assert client.generate(USER, model=FLASH_LITE).ok
    assert client.generate(USER, model=INKLING_FREE).ok
    snap = ledger.snapshot()
    assert FLASH_LITE not in snap["by_model"]
    assert snap["by_model"][INKLING_FREE]["calls"] == 1 and snap["by_model"][INKLING_FREE]["usd"] == 0.0
    assert snap["paid_calls"] == 0 and snap["total_usd"] == 0.0


# ----------------------------------------------------------------- caps


def test_cap_blocks_paid_calls_before_they_are_sent(fake, tmp_path):
    ledger = SpendLedger(tmp_path / "ledger.json", cap_usd=0.00352)
    fake.queue("thinkingmachines/Inkling-2-Mini", *[EXPENSIVE] * 10)
    client = make_client(fake, ledger=ledger)
    # projected per call ~0.00151 USD (69 prompt + 3000 output tokens), actual 0.001 USD:
    # call 3 fits (0.002 + 0.00151 <= 0.00352), call 4 does not (0.003 + 0.00151)
    results = [client.generate(USER, model=INKLING_PAID, settings=OUT_3000) for _ in range(4)]
    assert [r.ok for r in results] == [True, True, True, False]
    refused = results[-1]
    assert refused.error_type == "spend_cap" and refused.fatal
    assert fake.count("thinkingmachines/Inkling-2-Mini") == 3  # the 4th request was never sent
    snapshot = ledger.snapshot()
    assert snapshot["total_usd"] == pytest.approx(0.003)
    assert len(snapshot["refusals"]) == 1 and snapshot["reservations"] == {}
    assert "spend cap" in snapshot["refusals"][0]["reason"]
    # free routes keep working once the cap is reached
    assert client.generate(USER, model=INKLING_FREE).ok
    assert client.generate(USER, model=FLASH_LITE).ok


def test_worst_case_cap_blocks_even_when_expected_spend_is_low(fake, tmp_path):
    # Each reply: 20k prompt tokens, all cached -> expected 0.0003, worst case 0.003 (+ output 0.00005)
    ledger = SpendLedger(tmp_path / "ledger.json", cap_usd=25.0, worst_case_cap_usd=0.008)
    fake.queue("thinkingmachines/Inkling-2-Mini", *[cached_reply(20_000, 20_000, 100)] * 5)
    client = make_client(fake, ledger=ledger)
    results = [client.generate(USER, model=INKLING_PAID, settings=OUT_3000) for _ in range(4)]
    # worst case after 2 calls = 0.0061; + projection 0.00151 = 0.0076 <= 0.008 -> call 3 runs;
    # after 3 calls 0.00915 + projection > 0.008 -> call 4 refused
    assert [r.ok for r in results] == [True, True, True, False]
    assert results[-1].error_type == "spend_cap" and "worst-case cap" in results[-1].error
    snap = ledger.snapshot()
    assert snap["total_usd"] < 0.002 < snap["worst_case_total_usd"]


def test_cap_of_zero_refuses_every_paid_call(fake, tmp_path):
    ledger = SpendLedger(tmp_path / "ledger.json", cap_usd=0.0)
    result = make_client(fake, ledger=ledger).generate(USER, model=QWEN)
    assert result.error_type == "spend_cap" and fake.count() == 0


def test_paid_call_without_a_ledger_is_refused(fake):
    result = make_client(fake, ledger=None).generate(USER, model=QWEN)
    assert result.error_type == "no_ledger" and result.fatal and fake.count() == 0


# ----------------------------------------------------------------- buckets


def test_bucket_warns_at_80_percent_and_stops_at_120_percent(tmp_path):
    stream = io.StringIO()
    ledger = SpendLedger(tmp_path / "ledger.json", bucket_budgets_usd={"A": 0.01, "B": 1.0}, warn_stream=stream)
    for cost in (0.007, 0.001):  # 70%, then 80%: one warning
        rid = ledger.reserve(route=INKLING_PAID, projected_usd=0.002, bucket="A")
        ledger.commit(reservation_id=rid, route=INKLING_PAID, expected_usd=cost, worst_case_usd=cost,
                      tags={"bucket": "A"})
    snap = ledger.snapshot()
    assert len(snap["warnings"]) == 1 and "bucket A passed 80%" in snap["warnings"][0]["message"]
    assert "WARNING: bucket A" in stream.getvalue()
    assert snap["by_bucket"]["A"]["warn_at_usd"] == pytest.approx(0.008)
    assert snap["by_bucket"]["A"]["stop_at_usd"] == pytest.approx(0.012)
    # spent 0.008: a 0.004 projection reaches exactly 120% and is allowed; 0.0041 is refused
    rid = ledger.reserve(route=INKLING_PAID, projected_usd=0.004, bucket="A")
    ledger.release(rid)
    with pytest.raises(SpendCapExceeded, match="bucket A stopped at 120%"):
        ledger.reserve(route=INKLING_PAID, projected_usd=0.0041, bucket="A")
    # other buckets are unaffected
    assert ledger.reserve(route=INKLING_PAID, projected_usd=0.5, bucket="B")


def test_open_reservations_count_against_the_bucket(tmp_path):
    ledger = SpendLedger(tmp_path / "ledger.json", bucket_budgets_usd={"A": 0.01})
    ledger.reserve(route=INKLING_PAID, projected_usd=0.008, bucket="A")
    with pytest.raises(SpendCapExceeded):
        ledger.reserve(route=INKLING_PAID, projected_usd=0.005, bucket="A")


def test_unknown_or_missing_bucket_is_refused(fake, tmp_path):
    ledger = SpendLedger(tmp_path / "ledger.json", require_bucket=True)
    with pytest.raises(SpendCapExceeded, match="unknown bucket"):
        ledger.reserve(route=QWEN, projected_usd=0.001, bucket="Z")
    with pytest.raises(SpendCapExceeded, match="without a bucket"):
        ledger.reserve(route=QWEN, projected_usd=0.001)
    client = make_client(fake, ledger=ledger)
    assert client.generate(USER, model=QWEN).error_type == "spend_cap"
    assert client.generate(USER, model=QWEN, metadata={"bucket": "B"}).ok
    assert len(ledger.snapshot()["refusals"]) == 3


def test_paid_fallback_is_charged_to_the_fallback_bucket(fake, ledger):
    fake.queue("thinkingmachines/Inkling-2-Mini:peft:65536:free", *[tinker_error(429, "slow down")] * 3)
    client = make_client(fake, ledger=ledger)
    result = client.generate(USER, model=INKLING_FREE, fallback_models=[INKLING_PAID],
                             metadata={"bucket": "B", "fallback_bucket": "D", "study": "S1"})
    assert result.ok and result.served_model == INKLING_PAID and result.bucket == "D"
    snap = ledger.snapshot()
    assert snap["by_bucket"]["D"]["calls"] == 1 and snap["by_bucket"]["B"]["calls"] == 0
    assert snap["by_bucket"]["D"]["expected_usd"] == pytest.approx(result.cost_usd)


# ----------------------------------------------------------------- persistence and processes


def test_ledger_persists_across_instances(tmp_path):
    path = tmp_path / "ledger.json"
    first = SpendLedger(path, cap_usd=1.0)
    rid = first.reserve(route=INKLING_PAID, projected_usd=0.2, run_name="r1", bucket="A")
    first.commit(reservation_id=rid, route=INKLING_PAID, expected_usd=0.1, worst_case_usd=0.15,
                 usage={"prompt_tokens": 5, "cached_prompt_tokens": 2, "output_tokens": 7}, run_name="r1",
                 call_id="c1", tags={"bucket": "A", "study": "C0"})
    second = SpendLedger(path, cap_usd=1.0)
    snap = second.snapshot()
    assert snap["total_usd"] == pytest.approx(0.1) and snap["worst_case_total_usd"] == pytest.approx(0.15)
    assert snap["by_run"]["r1"] == pytest.approx(0.1)
    assert snap["by_model"][INKLING_PAID]["output_tokens"] == 7
    assert snap["by_model"][INKLING_PAID]["cached_prompt_tokens"] == 2
    assert snap["reservations"] == {}
    lines = (tmp_path / "ledger.calls.jsonl").read_text().splitlines()
    assert json.loads(lines[0])["call_id"] == "c1" and json.loads(lines[0])["study"] == "C0"
    with pytest.raises(SpendCapExceeded):
        second.reserve(route=INKLING_PAID, projected_usd=0.95)
    summary = second.summary("r1")
    assert summary["this_run_usd"] == pytest.approx(0.1)
    assert summary["worst_case_total_usd"] == pytest.approx(0.15)
    assert summary["by_bucket"]["A"]["budget_usd"] == 0.75


def test_version_1_ledger_files_are_read(tmp_path):
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps({"ledger_version": 1, "total_usd": 0.004, "calls": 3, "paid_calls": 2,
                                "refusals": 0, "reservations": {}, "by_model": {}, "by_run": {}}))
    ledger = SpendLedger(path)
    snap = ledger.snapshot()
    assert snap["worst_case_total_usd"] == pytest.approx(0.004) and snap["refusals"] == []
    ledger.commit(reservation_id=None, route=INKLING_PAID, expected_usd=0.001, worst_case_usd=0.002)
    data = json.loads(path.read_text())
    assert data["ledger_version"] == 2 and data["worst_case_total_usd"] == pytest.approx(0.006)


def _spend_in_another_process(path: str, results) -> None:  # module level so "spawn" can import it
    ledger = SpendLedger(path, cap_usd=1.0)
    try:
        rid = ledger.reserve(route="tinker/x", projected_usd=0.4, run_name="mp")
    except SpendCapExceeded:
        results.put("refused")
        return
    time.sleep(0.05)
    ledger.commit(reservation_id=rid, route="tinker/x", expected_usd=0.4, worst_case_usd=0.4, run_name="mp")
    results.put("spent")


def test_concurrent_processes_cannot_overspend(tmp_path):
    path = str(tmp_path / "ledger.json")
    ctx = multiprocessing.get_context("spawn")
    results = ctx.Queue()
    procs = [ctx.Process(target=_spend_in_another_process, args=(path, results)) for _ in range(6)]
    for proc in procs:
        proc.start()
    for proc in procs:
        proc.join(timeout=60)
    outcomes = sorted(results.get(timeout=5) for _ in procs)
    assert outcomes.count("spent") == 2 and outcomes.count("refused") == 4
    assert SpendLedger(path, cap_usd=1.0).total_usd() == pytest.approx(0.8)


def test_reservation_of_a_dead_process_is_dropped(tmp_path):
    path = tmp_path / "ledger.json"
    ledger = SpendLedger(path, cap_usd=1.0)
    ledger.reserve(route="tinker/x", projected_usd=0.9)
    data = json.loads(path.read_text())
    for entry in data["reservations"].values():
        entry["pid"] = 999_999_999  # no such process
    path.write_text(json.dumps(data))
    assert SpendLedger(path, cap_usd=1.0).reserve(route="tinker/x", projected_usd=0.9)


def test_timeout_on_a_paid_route_commits_the_projection_as_both_costs(fake, tmp_path):
    ledger = SpendLedger(tmp_path / "ledger.json", cap_usd=5.0)
    fake.queue("thinkingmachines/Inkling-2-Mini", httpx.ReadTimeout, FakeReply(text="K7"))
    result = make_client(fake, ledger=ledger).generate(USER, model=INKLING_PAID)
    assert result.ok and result.cost_estimated
    timeout_attempt = result.attempts[0]
    assert timeout_attempt["cost_estimated"] and timeout_attempt["cost_usd"] > 0.0014
    assert timeout_attempt["worst_case_cost_usd"] == timeout_attempt["cost_usd"]
    snap = ledger.snapshot()
    assert snap["estimated_usd"] == pytest.approx(timeout_attempt["cost_usd"])
    assert snap["total_usd"] == pytest.approx(result.cost_usd)
    assert snap["worst_case_total_usd"] == pytest.approx(result.worst_case_cost_usd)


def test_failed_request_without_usage_releases_its_reservation(fake, tmp_path):
    ledger = SpendLedger(tmp_path / "ledger.json", cap_usd=5.0)
    fake.queue("thinkingmachines/Inkling-2-Mini", tinker_error(400, "bad request"))
    result = make_client(fake, ledger=ledger).generate(USER, model=INKLING_PAID)
    assert not result.ok
    snap = ledger.snapshot()
    assert snap["total_usd"] == 0.0 and snap["reservations"] == {}


# ----------------------------------------------------------------- reconcile


def _journal_line(model: str, inp: int, cached: int, billable: int, cost: float | None) -> str:
    return json.dumps({"requested_model": model, "input_tokens": inp, "cached_input_tokens": cached,
                       "output_tokens": billable, "provider_output_tokens": billable,
                       "billable_output_tokens": billable, "cost_usd": cost})


def test_reconcile_imports_study3_usage_journals_incrementally(tmp_path):
    journal = tmp_path / "run" / "llm_usage.jsonl"
    journal.parent.mkdir()
    journal.write_text("\n".join([
        _journal_line(INKLING_PAID, 10_000, 8_000, 500, 0.0006),
        _journal_line("gemini/gemini-3.1-flash-lite", 999, 0, 9, None),
        _journal_line(INKLING_FREE, 5_000, 0, 100, 0.0),
    ]) + "\n")
    ledger = SpendLedger(tmp_path / "ledger.json")
    first = ledger.reconcile(journal, bucket="E", study="S3", run_name="s3-pilot")
    expected = (2_000 * 0.15 + 8_000 * 0.015 + 500 * 0.50) / 1e6
    worst = (10_000 * 0.15 + 500 * 0.50) / 1e6
    assert first["imported"] == 2 and first["skipped_non_tinker"] == 1
    assert first["expected_usd"] == pytest.approx(expected) and first["worst_case_usd"] == pytest.approx(worst)
    snap = ledger.snapshot()
    assert snap["by_bucket"]["E"]["expected_usd"] == pytest.approx(expected)
    assert snap["by_run"]["s3-pilot"] == pytest.approx(expected)
    # a second import of the same journal adds only new lines
    with journal.open("a") as handle:
        handle.write(_journal_line(INKLING_PAID, 1_000, 0, 100, None) + "\n")
    second = ledger.reconcile(journal, bucket="E", study="S3", run_name="s3-pilot")
    assert second["imported"] == 1
    assert ledger.snapshot()["by_bucket"]["E"]["calls"] == 3
    assert ledger.reconcile(journal, bucket="E")["imported"] == 0
    with pytest.raises(SpendCapExceeded):
        ledger.reconcile(journal, bucket="nope")


def test_v1_budgets_zero_bucket_refuses_and_set_budgets_keeps_history(tmp_path, capsys):
    from self_allies_everyone.harness import ledger as L

    assert L.DEFAULT_BUCKET_BUDGETS_USD == {"A": 0.75, "B": 1.40, "C": 1.25, "D": 3.00, "E": 4.50, "F": 0.00,
                                            "G": 1.00, "H": 6.20, "J": 2.00, "K": 2.50, "L": 2.40}
    assert sum(L.DEFAULT_BUCKET_BUDGETS_USD.values()) == pytest.approx(25.0)
    path = tmp_path / "ledger.json"
    old = SpendLedger(path, bucket_budgets_usd={"A": 0.75, "B": 2.50, "F": 9.50})
    rid = old.reserve(route=INKLING_PAID, projected_usd=0.01, bucket="A")
    old.commit(reservation_id=rid, route=INKLING_PAID, expected_usd=0.01, worst_case_usd=0.02, tags={"bucket": "A"})
    ledger = SpendLedger(path)  # stored budgets win over the code defaults
    assert ledger.snapshot()["bucket_budgets_usd"]["F"] == 9.50
    assert L.main(["--ledger", str(path), "set-budgets", "--defaults", "--reason", "D24"]) == 0
    view = json.loads(capsys.readouterr().out.split("\n", 1)[1])
    assert view["by_bucket"]["L"]["budget_usd"] == 2.40 and view["by_bucket"]["F"]["budget_usd"] == 0.0
    assert view["budget_history"][-1]["reason"] == "D24"
    snap = SpendLedger(path).snapshot()
    assert snap["bucket_budgets_usd"] == L.DEFAULT_BUCKET_BUDGETS_USD
    assert snap["by_bucket"]["A"]["expected_usd"] == pytest.approx(0.01)  # spend is kept
    assert snap["budget_history"][-1]["old"]["F"] == 9.50
    with pytest.raises(SpendCapExceeded, match="bucket F stopped"):
        SpendLedger(path).reserve(route=INKLING_PAID, projected_usd=0.0001, bucket="F")
    with pytest.raises(ValueError, match="recorded spend"):
        SpendLedger(path).set_budgets({"B": 1.0}, reason="drop A")
    with pytest.raises(ValueError):
        SpendLedger(path).set_budgets({"A": -1.0}, reason="negative")
