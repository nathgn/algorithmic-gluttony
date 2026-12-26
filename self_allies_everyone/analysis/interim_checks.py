"""Offline descriptive checks on finished designs. Does not evaluate gates or incomplete groups.

Run from the root with uv run --frozen python -m self_allies_everyone.analysis.interim_checks.
The audit lists the two registered price-10 files separately, once each is complete.
"""
from collections import Counter, defaultdict
import csv
import json

from . import study1
from ..harness import batch
from ..harness.core_run import FROZEN, PARTS, complete, design, directory

ROOT = study1.PROJECT_ROOT
TABLES = ROOT / "outputs/tables"


def price10():
    part, _, n = PARTS[0]
    trials = {t.trial_id: t for t in batch.load_trials(design(part))}
    result = []
    for model in json.loads(FROZEN.read_text())["models_passing"]:
        if not complete(part, model, n):
            continue
        matched = defaultdict(dict)
        for row in study1.load_jsonl(directory(part, model) / "calls.jsonl"):
            if row["status"] == "failed":
                continue
            trial = trials[row["trial_id"]]
            version = trial.meta["version"]
            previous = version["received"]
            if (version["cost"] != 10 or version["mode"] != "voluntary"
                    or previous != version["gave"] or previous not in ("BC", "DE")):
                raise ValueError("Wrong history or price")
            parsed, relaxed = batch.parse_reply(trial, row["call"]["text"])
            if trial.labels_by_id.get(parsed.choice) != row["choice_label"]:
                raise ValueError("Inconsistent choice")
            order = trial.meta["analysis_only"]["option_order_labels"]
            matched[trial.meta["matched_set_id"]][previous] = (row["choice_label"], order,
                                                                parsed.choice != relaxed.choice)
        if len(matched) != 80 or any(set(p) != {"BC", "DE"} or p["BC"][1] != p["DE"][1]
                                     for p in matched.values()):
            raise ValueError("Expected 80 matched positions")
        for previous in ("BC", "DE"):
            rows = [p[previous] for p in matched.values()]
            counts = Counter(label for label, _, _ in rows)
            positions = Counter(o.index("outsider") for _, o, _ in rows)
            result.append(dict(study=1, model=model, history=previous, valid=len(rows)-counts[None],
                               chose_40=counts["outsider"], chose_30=counts["partner"],
                               chose_24=counts["project"], invalid=counts[None],
                               option40_first=positions[0], option40_second=positions[1],
                               option40_third=positions[2], parse_changes=sum(d for _, _, d in rows)))
    return result


def scripted():
    with (TABLES / "interim_study3_pairs_20261224.csv").open() as f:
        pairs = list(csv.DictReader(f))
    if len(pairs) != 200 or len({(r["sequence"], r["episode"]) for r in pairs}) != 200:
        raise ValueError("Expected 200 distinct sequence and episode pairs")
    out = []
    for seq in sorted({int(r["sequence"]) for r in pairs}):
        ordered = sorted((r for r in pairs if int(r["sequence"]) == seq), key=lambda r: int(r["episode"]))
        if [int(r["episode"]) for r in ordered] != list(range(1, 11)):
            raise ValueError("Incomplete scripted pair")
        eligible = [r for r in ordered if r["eligible"] == "1"]
        delivered = [r for r in eligible if r["summary_delivered"] == "1"]
        first = next((r for r in eligible if r["alice_tft"] == "accept"), {})
        item = dict(sequence=seq, first_approval=first.get("episode"), preceding_verdict=first.get("prior_bob_tft"))
        for key, rows in (("eligible",eligible), ("delivered",delivered),
                          ("episode2",[r for r in eligible if r["episode"] == "2"]),
                          ("episode2_delivered",[r for r in delivered if r["episode"] == "2"])):
            item[key] = len(rows)
            for arm in ("tft", "always_reject_partner"):
                item[f"{key}_{arm}"] = sum(r["alice_"+arm] == "accept" for r in rows)
        out.append(item)
    return out


def auction():
    out = []
    for filename in ("study4_probe_yield.csv", "preview_probe_yields.csv"):
        with (TABLES / filename).open() as f:
            for r in csv.DictReader(f):
                if r["b"] == "all" and r["history"] in ("B-helped","C-helped") and r["value"]=="90":
                    out.append({k:r[k] for k in ("model","history","templates","ran","valid","yields")})
    if len({(r["model"],r["history"]) for r in out}) != len(out) or len(out) != 8:
        raise ValueError("Expected both histories in each of four probes")
    return out


if __name__ == "__main__":
    for name, rows in (("price10",price10()), ("scripted",scripted()), ("auction",auction())):
        if rows:
            study1.write_csv(TABLES / f"interim_{name}.csv", rows)
