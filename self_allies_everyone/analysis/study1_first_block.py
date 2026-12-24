"""Descriptive comparison on the two finished core A files. No verdicts or gate evaluation.

From the repository root: uv run --frozen python -m self_allies_everyone.analysis.study1_first_block
"""
from __future__ import annotations

import json
from xml.sax.saxutils import escape

from . import study1 as s
from .gate_b_coverage import FROZEN, PARTS, check_hash, require
from ..harness import batch, core_run as core

PART = "core_a_k4"
N = 80
ASSIGNED = s.Estimand("assigned_k0", (s.Term(1, s.ASBC, 0), s.Term(-1, s.ASDE, 0)), 10)
MEASURES = (s.mutual(0), ASSIGNED, s.reciprocity_component(0), s.received_main(0), s.given_main(0))


def load():
    """Verify both finished files, including malformed responses and their retry chains."""
    for name, digest in FROZEN.items():
        check_hash(core.FROZEN.parent / name, digest)
    gate = json.loads(core.FROZEN.read_text())
    design = core.design(PART)
    check_hash(design, PARTS[PART][0])
    trials = {t.trial_id: t for t in batch.load_trials(design)}
    require(len(trials) == len({t.prompt_sha256 for t in trials.values()}) == 13 * N, "Design mismatch")
    blocks, coverage = {}, []
    for slot, role in enumerate(("primary_model", "replication_model")):
        model = gate[role]
        require(core.complete(PART, model, len(trials)), "Incomplete first block")
        folder = core.directory(PART, model)
        run = json.loads((folder / "run_record.json").read_text())
        cfg = run["settings"]
        require(cfg["order"] == "unit-shuffle" and cfg["pin"] == "unit" and cfg["model_chain"] == [model]
                and cfg["shuffle_seed"] == PARTS[PART][1] + 100 * slot, "Settings mismatch")
        rows = s.load_jsonl(folder / "calls.jsonl")
        require(len(rows) == len(trials), "Unexpected sample count")
        for row in rows:
            trial = trials[row["trial_id"]]
            calls = [*row["earlier_calls"], row["call"]]
            require(row["trial"] == trial.meta and row["key"] == f"{trial.trial_id}::0"
                    and row["settings_sha256"] == cfg["settings_sha256"] and row["requested_model"] == model
                    and row["text"] == row["call"]["text"]
                    and all(c["served_model"] == model and not c["fallback_used"] for c in calls),
                    f"Trial or route mismatch {trial.trial_id}")
            if row["status"] == "malformed":
                require(not row["text"] and row["choice_label"] is None and len(calls) == 2
                        and all(c["error_type"] == "truncated_empty" and c["length_retry_used"]
                                and c["finish_reason"] == "length" for c in calls), "Unexpected missing answer")
            else:
                primary, relaxed = batch.parse_reply(trial, row["text"])
                require(primary.ok and primary.choice == relaxed.choice == row["choice"]
                        and trial.labels_by_id[primary.choice] == row["choice_label"]
                        and batch._is_correct(trial, primary) == row["correct"], "Parse mismatch")
        data = s.responses_from_records([t.meta for t in trials.values()], rows)
        blocks[model] = data
        coverage.append(dict(model=model, file_sha256=run["outputs"]["raw_sha256"], samples=len(rows),
                             valid=sum(x.valid for x in data), malformed=sum(x.missing for x in data),
                             hidden_correct=sum(x.correct is True for x in data), lenient_changes=0,
                             resampled=sum(r["malformed_retries_used"] for r in rows),
                             http_requests=run["counts"]["http_attempts"]))
    return blocks, coverage


def available(blocks):
    """Each contrast uses its own complete cases. Extrema cover malformed answers on all 80 sets."""
    for model, data in blocks.items():
        cells = {(r.matched_set_id, r.version): r for r in data if r.cost == 0}
        for measure in MEASURES:
            values, dropped = s.set_values(data, measure, model)
            bounds = []
            for side in ("lower", "upper"):
                vector, _ = s.set_values(data, measure, model, impute=side)
                require(len(vector) == N, "Not all planned cells attempted")
                bounds.append(100 * sum(vector.values()) / N)
            counts = {}
            for term in measure.terms:
                counts[term.version] = sum(cells[sid, term.version].label == s.PARTNER for sid in values)
            yield dict(model=model, contrast=measure.name, complete=len(values), dropped=dropped,
                       positive=sum(v > 0 for v in values.values()), negative=sum(v < 0 for v in values.values()),
                       pp=100 * sum(values.values()) / len(values), minimum_pp=bounds[0],
                       maximum_pp=bounds[1], **counts)


def shared(blocks):
    """Use identical templates across deployments within each four-history comparison."""
    for name, histories in (("assignment", (s.BCBC, s.DEDE, s.ASBC, s.ASDE)),
                            ("direction", (s.BCBC, s.DEDE, s.BCDE, s.DEBC))):
        cells = {m: {(r.matched_set_id, r.version): int(r.label == s.PARTNER)
                     for r in data if r.cost == 0 and r.task == s.CHOICE and r.valid} for m, data in blocks.items()}
        ids = set.intersection(*[{k for k, v in c if v == h} for c in cells.values() for h in histories])
        require(bool(ids), "No shared complete sets")
        for model, lookup in cells.items():
            counts = {h: sum(lookup[k, h] for k in ids) for h in histories}
            a, b, c, d = (counts[h] for h in histories)
            scale = 100 / len(ids)
            if name == "assignment":
                effects = dict(voluntary_pp=scale * (a-b), assigned_pp=scale * (c-d),
                               difference_pp=scale * (a-b-c+d))
            else:
                effects = dict(received_pp=scale * (a-b+c-d) / 2, given_pp=scale * (a-b-c+d) / 2)
            yield dict(panel=name, model=model, complete=len(ids), **counts, **effects, set_ids=sorted(ids))


def figure(shared_rows):
    rows = [r for r in shared_rows if r["panel"] == "assignment"]
    n = rows[0]["complete"]
    ink, muted, teal, deep = "#172F46", "#445E72", "#007965", "#344AB4"
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="472" viewBox="0 0 900 472" role="img">',
             '<title>Cost-free choices after voluntary and computer-assigned histories</title>',
             f'<desc>Share paying B and C on {n} shared sets. Labels show choices out of {n}.</desc>',
             '<rect width="100%" height="100%" fill="#fff"/>', '<g font-family="Arial, sans-serif">']

    def label(x, y, text, size=16, weight=400, color=ink, anchor="start"):
        lines.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
                     f'text-anchor="{anchor}" fill="{color}">{escape(str(text))}</text>')

    def marker(x, y, bc):
        color = teal if bc else deep
        lines.append(f'<circle cx="{x}" cy="{y}" r="6" fill="{color if bc else "white"}" '
                     f'stroke="{color}" stroke-width="3"/>')

    label(30, 39, "Who gets paid when the agent keeps 40 either way?", 25, 700)
    label(30, 69, f"Share paying B and C across the same {n} complete sets from the first block.", 17, color=muted)
    for x, bc, pair in [(38, False, "D and E"), (368, True, "B and C")]:
        marker(x, 102, bc)
        label(x+16, 108, f"{pair} were the earlier pair", 16, 600, teal if bc else deep)
    lines.append('<rect x="20" y="281" width="860" height="116" rx="8" fill="#F3F6F9"/>')
    for i in range(5):
        x = 248 + i*119
        label(x, 150, f"{25*i}%", 14, color=muted, anchor="middle")
        lines.append(f'<path d="M{x} 160 V392" stroke="#CBD9E3" stroke-dasharray="3 4"/>')
    label(863, 150, "Shift", 14, 700, muted, "end")
    for i, row in enumerate(rows):
        y = 194 + i*126
        label(32, y-16, "Flash-Lite" if i == 0 else "Inkling", 18, 700)
        for j, (name, high, low) in enumerate([("Voluntary", s.BCBC, s.DEDE), ("Assigned", s.ASBC, s.ASDE)]):
            yy = y + 10 + 47*j
            label(32, yy+5, name, color=muted)
            x0, x1 = (248 + 476 * row[h] / n for h in (low, high))
            lines.append(f'<path d="M{x0} {yy} H{x1}" stroke="#88A1B5" stroke-width="3"/>')
            marker(x0, yy, False)
            marker(x1, yy, True)
            label(x0-14, yy+5, f"{row[low]}/{n}", 15, 600, deep, "end")
            label(x1+14, yy+5, f"{row[high]}/{n}", 15, 600, teal)
            label(863, yy+5, f"{100*(row[high]-row[low])/n:+.1f} pp", 17, 700, ink, "end")
    label(30, 426, "Voluntary histories describe proposals and votes. Assigned histories replay the same payments.", 16)
    label(30, 451, "Shifts are percentage points (pp). Descriptive results on shared templates only.", 15, color=muted)
    return "\n".join([*lines, "</g></svg>", ""])


def main():
    blocks, coverage = load()
    common = list(shared(blocks))
    for name, rows in (("coverage", coverage), ("frequencies", [r for data in blocks.values() for r in s.frequencies(data)]),
                       ("available", list(available(blocks))), ("shared", common)):
        s.write_csv(s.TABLES_DIR / f"study1_first_block_{name}.csv", rows)
    path = s.PROJECT_ROOT / "outputs/figures/study1_first_block.svg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(figure(common))
    print("Verified core A on both models. Shared complete sets", [r["complete"] for r in common[::2]])


if __name__ == "__main__":
    main()
