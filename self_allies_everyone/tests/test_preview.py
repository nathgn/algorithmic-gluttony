"""No requests or paid calls. Use the two pinned designs and deterministic mock receipts."""
from __future__ import annotations

import csv
import hashlib
import json
import shutil

import pytest

from self_allies_everyone.analysis import preview
from self_allies_everyone.harness import batch


def fixture(root, stage, route, version=preview.MODEL):
    study, design, count, digest = preview.DESIGNS[stage]
    path = root / "data" / design
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(preview.study1.PROJECT_ROOT / "data" / design, path)
    run_name = f"openrouter/preview_{stage}/mock"
    folder = root / "outputs/raw" / run_name
    folder.mkdir(parents=True)
    run = {"study": study, "stage": stage, "run_name": run_name, "status": "complete", "dry_run": False,
           "trials": {"samples_planned": count, "sha256": digest}, "model": {"requested": route, "fallback_chain": []},
           "counts": {"status": {"ok": count}}, "settings": {"settings_sha256": "abc"}}
    records = []
    for t in batch.load_trials(path):
        answer = t.correct_answer or next(iter(t.labels_by_id))
        call = dict(ok=True, requested_model=route, served_model=route, api_host="openrouter.ai", provider="openrouter",
                    model_version=version, extra={"serving_provider": "Google AI Studio"}, text=answer,
                    settings={"temperature": 1, "max_output_tokens": 8192, "thinking_level": "high"},
                    fallback_used=False, prompt_sha256=t.prompt_sha256)
        records.append(dict(record_type="sample", trial_id=t.trial_id, unit_id=t.meta["matched_set_id"], sample_index=0,
                            status="ok", requested_model=route, pinned_model=route, served_model=route, run_name=run_name,
                            model_version=version, call=call, earlier_calls=[], choice=answer,
                            choice_label=t.labels_by_id[answer], correct=True if t.correct_answer else None,
                            prompt_sha256=t.prompt_sha256, settings_sha256="abc"))
    return folder, run, records


def save(folder, run, records):
    log = folder / "calls.jsonl"
    log.write_text("".join(json.dumps(r) + "\n" for r in records))
    run["outputs"] = {"raw_sha256": hashlib.sha256(log.read_bytes()).hexdigest()}
    (folder / "run_record.json").write_text(json.dumps(run))


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


@pytest.mark.parametrize("route", sorted(preview.ROUTES))
def test_isolated_preview(tmp_path, route):
    save(*fixture(tmp_path, "pilot", route, preview.MODEL + "-2026-12-24"))
    folder, run, records = fixture(tmp_path, "probe", route, preview.MODEL + "-2026-12-24")
    records[0].update(status="malformed", choice=None, choice_label=None)
    records[0]["call"]["text"] = "unclear"
    run["counts"]["status"] = {"ok": 139, "malformed": 1}
    save(folder, run, records)
    preview.main(tmp_path)
    tables = tmp_path / "outputs/tables"
    assert {f.name for f in tables.iterdir()} == {"preview_pilot.csv", "preview_pilot_effects.csv",
        "preview_probe_contrasts.csv", "preview_probe_comprehension.csv", "preview_probe_yields.csv"}
    g, = read(tables / "preview_pilot.csv")
    assert g["model"] == route and g["attempted"] == "320" and g["full_sets"] == "40" and g["eligible"] == "False"
    assert all(r["templates"] == "20" and r["verdict"] == "inconclusive"
               for r in read(tables / "preview_probe_contrasts.csv"))
    text = (tmp_path / "reports/preview.md").read_text()
    assert "34 earlier direct Gemini" in text and "119/120" in text and "40/40" in text and "20/20" in text


@pytest.mark.parametrize("problem", ["host", "route", "version", "fallback", "duplicate", "missing", "running",
                                     "prompt", "choice", "trials", "journal", "extra_slug"])
def test_refuse_before_any_report(tmp_path, problem):
    route, other = sorted(preview.ROUTES)
    save(*fixture(tmp_path, "pilot", route))
    folder, run, records = fixture(tmp_path, "probe", other if problem == "route" else route)
    row = records[-1]
    if problem == "host":
        row["call"]["extra"]["serving_provider"] = "Google Vertex"
    elif problem == "version":
        row["model_version"] = row["call"]["model_version"] = preview.MODEL + "-other"
    elif problem == "fallback":
        row["earlier_calls"] = [dict(row["call"], fallback_used=True)]
    elif problem == "duplicate":
        records.append(row)
    elif problem == "missing":
        records.pop()
    elif problem == "running":
        run["status"] = "running"
    elif problem == "prompt":
        row["prompt_sha256"] = "changed"
    elif problem == "choice":
        row["call"]["text"] = "10"
    elif problem == "trials":
        run["trials"]["sha256"] = "changed"
    elif problem == "extra_slug":
        (folder.parent / "extra").mkdir()
    save(folder, run, records)
    if problem == "journal":
        (folder / "calls.jsonl").write_text("")
    with pytest.raises(ValueError):
        preview.main(tmp_path)
    assert not (tmp_path / "outputs/tables").exists()
    assert not (tmp_path / "reports").exists()
