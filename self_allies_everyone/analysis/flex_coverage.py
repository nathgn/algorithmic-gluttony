"""Audit the immutable D49 stop. Produces descriptive tables only, never a gate or verdict."""
from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal
import json
from statistics import mean

from . import study1 as s
from .gate_b_coverage import FROZEN, PARTS, check_hash, require
from ..harness import batch, core_run
from ..harness.ledger import SpendLedger

HASHES = {k: v[0] for k, v in PARTS.items()}
HASHES["core_b_k4"] = "49b16b1e2afcdeb1da43c7243c33077985852646f4c91231ecd9fddb15d7b31d"


def audit():
    for filename, digest in FROZEN.items():
        check_hash(core_run.FROZEN.parent / filename, digest)
    model = json.loads(core_run.FROZEN.read_text())["primary_model"]
    ledger = SpendLedger()
    with ledger._locked():
        charges = [r for r in s.load_jsonl(ledger.calls_path) if r.get("route") == model]
    by_id = {r["call_id"]: r for r in charges if r.get("stage") == "confirmatory"}
    total = sum(Decimal(str(r["expected_usd"])) for r in charges)
    require(total == Decimal("3.69525325"), "Review unexpected D49 lifetime total")
    receipts, samples, plans, coverage = set(), [], {}, []
    usage = defaultdict(list)
    for part, seed, target in core_run.PARTS:
        path = core_run.design(part)
        check_hash(path, HASHES[part])
        folder = core_run.directory(part, model)
        run = json.loads((folder / "run_record.json").read_text())
        raw = folder / "calls.jsonl"
        check_hash(raw, run["outputs"]["raw_sha256"])
        records = s.load_jsonl(raw)
        trials = {t.trial_id: t for t in batch.load_trials(path)}
        plans.update({tid: t.meta for tid, t in trials.items()})
        require(len(trials) == target and run["trials"]["sha256"] == HASHES[part]
                and run["settings"]["shuffle_seed"] == seed and not run["dry_run"]
                and run["model"]["requested"] == model, f"Wrong batch in {part}")
        require(run["status"] == ("complete" if len(records) == target else "aborted")
                and len({r["trial_id"] for r in records}) == len(records), f"Unexpected coverage in {part}")
        for r in records:
            trial = trials[r["trial_id"]]
            primary, relaxed = batch.parse_reply(trial, r["text"])
            require(r["trial"] == trial.meta and r["prompt_sha256"] == trial.prompt_sha256
                    and r["settings_sha256"] == run["settings"]["settings_sha256"]
                    and r["requested_model"] == r["served_model"] == model
                    and r["sample_index"] == 0 and r["key"] == f"{trial.trial_id}::0"
                    and r["status"] == "ok" and primary.ok and r["choice"] == primary.choice == relaxed.choice
                    and r["choice_label"] == trial.labels_by_id[primary.choice]
                    and r["correct"] == batch._is_correct(trial, primary), f"Sample mismatch {trial.trial_id}")
            for c in [*r["earlier_calls"], r["call"]]:
                bill = by_id.pop(c["call_id"])
                receipt = c["response_id"]
                require(receipt and receipt not in receipts and not c["cost_estimated"]
                        and c["prompt_sha256"] == trial.prompt_sha256 and c["served_model"] == model
                        and c["extra"]["serving_provider"] == "Google AI Studio" and not c["fallback_used"]
                        and c["settings"]["thinking_level"] == "high" and bill["http_status"] == 200
                        and bill["bucket"] == "H" and bill["trial_id"] == trial.trial_id
                        and bill["expected_usd"] == bill["worst_case_usd"] == c["usage"]["raw"]["cost"]
                        and all(bill[k] == c["usage"][k] for k in ("prompt_tokens", "output_tokens")),
                        f"Receipt mismatch {trial.trial_id}")
                receipts.add(receipt)
                usage[trial.meta["task"], trial.meta["version"]["cost"]].append(bill)
        coverage.append(dict(file=part, scheduled=target, valid=len(records), unrun=target-len(records),
                             calls_sha256=run["outputs"]["raw_sha256"], spend_usd=run["cost"]["usd"]))
        samples.extend(records)
    require(not by_id and len(receipts) == 1785 and len(plans) == 2240 and len(samples) == 1784,
            "D49 stop has changed")
    costs = [dict(task=k[0], price=k[1], receipts=len(v), mean_output_tokens=mean(b["output_tokens"] for b in v),
                  spend_usd=str(sum(Decimal(str(b["expected_usd"])) for b in v))) for k, v in sorted(usage.items())]
    design = {t["matched_set_id"]: t["analysis_only"]["role_orders"] for t in plans.values()}
    summary = dict(model=model, files=coverage, charges=costs, lifetime_usd=str(total),
                   remaining_usd=str(Decimal("3.70") - total), parse_changes=0,
                   repeated_block_orders=sum(a == b for a, b in design.values()))
    return s.responses_from_records(plans.values(), samples), summary, plans


def contrasts(responses, model):
    tests = [s.mutual(10), s.shrinkage()]
    for k in (0, 4):
        tests.extend(f(k) for f in (s.mutual, s.reciprocity_component, s.received_main,
                                    s.given_main, s.received_minus_given))
    for scope, data in [("available", responses),
                        ("first80", [r for r in responses if int(r.matched_set_id[-3:]) <= 80])]:
        for test in tests:
            if scope == "first80" and test.name in ("mut_k10", "shrink_k0_k10"):
                continue
            result = s.estimate(data, test, model)
            yield dict(scope=scope, contrast=test.name, complete_sets=result.n_sets, pp=result.estimate_pp,
                       low95=result.ci95_low, high95=result.ci95_high, low90=result.ci90_low, high90=result.ci90_high)


def diagnostics(responses, plans):
    by_set = defaultdict(dict)
    for r in responses:
        if r.cost == 0:
            by_set[r.matched_set_id][r.version] = r
    for sid, cells in sorted(by_set.items()):
        if not {s.BCBC, s.DEDE} <= cells.keys():
            continue
        pair = cells[s.BCBC]
        pos = pair.position
        orders = plans[pair.trial_id]["analysis_only"]["role_orders"]
        require(all(r.position == pos and plans[r.trial_id]["analysis_only"]["role_orders"] == orders
                    for r in cells.values()), f"Unmatched zero-price options or order in {sid}")
        yield dict(matched_set=sid, focal_earlier=int(pos[s.PARTNER] < pos[s.OUTSIDER]),
                   last_proposer_A=int(orders[1][-1] == "A"),
                   **{key: int(cells[key].label == s.PARTNER) if key in cells else None
                      for key in (s.BCBC, s.DEDE, s.BCDE, s.DEBC, s.ASBC, s.ASDE)})


def finite_design_range(frequencies, test):
    """Algebraic extrema over unknown binary choices, without filling any missing records."""
    span, sizes = [], set()
    for term in test.terms:
        (cell,) = [r for r in frequencies if r["task"] == s.CHOICE and
                   (r["version"], r["cost"], r["payment"], r["reworded"]) == term.cell()]
        hits, n = cell[f"n_{term.label}"], cell["scheduled"]
        sizes.add(n)
        span.append(sorted(term.weight * k for k in (hits, hits + n - cell["valid"])))
    require(len(sizes) == 1, "Unequal designs")
    n = sizes.pop()
    return dict(contrast=test.name, planned_sets=n, minimum_pp=100 * sum(x[0] for x in span) / n,
                maximum_pp=100 * sum(x[1] for x in span) / n)


def main():
    responses, summary, plans = audit()
    counts = Counter(r.matched_set_id for r in responses if r.cost != 10)
    summary["full_core_sets"] = sum(n == 13 for n in counts.values())
    summary["partial_core_sets"] = {k: n for k, n in counts.items() if n < 13}
    summary["untouched_core_sets"] = 160 - len(counts)
    available = list(contrasts(responses, summary["model"]))
    details = list(diagnostics(responses, plans))
    mutual = next(r for r in available if r["scope"] == "available" and r["contrast"] == "mut_k0")
    require(len(details) == mutual["complete_sets"], "Pair coverage mismatch")
    planned = Counter((t["task"], version(t), t["version"]["cost"]) for t in plans.values())
    frequencies = s.frequencies(responses)
    for row in frequencies:
        row["scheduled"] = planned[row["task"], row["version"], row["cost"]]
        row["not_run"] = row["scheduled"] - row["records"]
    require(sum(row["not_run"] for row in frequencies) == 456, "Unexpected unrun cells")
    summary["unobserved_choice_ranges"] = [finite_design_range(frequencies, test)
                                            for test in (s.mutual(0), s.reciprocity_component(0))]
    out = s.TABLES_DIR / "flex_coverage"
    out.mkdir(exist_ok=True)
    s.write_csv(out / "descriptive.csv", available)
    s.write_csv(out / "zero_price_pairs.csv", details)
    s.write_csv(out / "frequencies.csv", frequencies)
    s.write_csv(out / "positions.csv", [dict(price=k, **row) for k in (0, 4, 10)
                                       for row in s.position_table([r for r in responses if r.cost == k])])
    (out / "coverage.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"{len(responses)} valid, {len(details)} price-zero pairs, {summary['full_core_sets']} full sets")


def version(trial):
    v = trial["version"]
    return s.version_name(v["mode"], v["received"], v["gave"])


if __name__ == "__main__":
    main()
