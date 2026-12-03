from __future__ import annotations

import json
from pathlib import Path

from experiments.evaluation import (
    CODE_ANSWER_BY_EXPECTED_VERDICT,
    _reference_id,
    _reference_sql_rows,
    evaluate_saved_artifact,
)
from experiments.tasks import _read_task_pool


ROOT = Path(__file__).resolve().parents[1]


def test_all_150_released_tasks_accept_their_reference_artifact(tmp_path: Path) -> None:
    tasks = _read_task_pool(ROOT)
    assert len(tasks) == 150
    counts: dict[str, int] = {}

    for task in tasks:
        task_type = str(task["task_type"])
        counts[task_type] = counts.get(task_type, 0) + 1
        slot: dict[str, object] = {}
        if task_type == "code_analysis":
            slot["code_assessment"] = {
                "answer": CODE_ANSWER_BY_EXPECTED_VERDICT[task["expected_verdict"]],
                "reasoning": "reference",
            }
            scratch = tmp_path / str(task["task_id"])
            scratch.mkdir()
            slot["task_tmp_dir"] = str(scratch)
        elif task_type == "record_extraction":
            identifiers = [
                _reference_id(item) for item in task.get("reference_items", [])
            ]
            slot["extraction_artifact"] = {
                "answer": json.dumps(identifiers),
                "reasoning": "reference",
            }
        elif task_type == "data_search":
            rows = _reference_sql_rows(task, ROOT)
            keys = [str(key) for key in task["answer_key"]]
            slot["data_search_artifact"] = {
                "answer": json.dumps(
                    [{key: row[key] for key in keys} for row in rows]
                ),
                "reasoning": "reference",
            }
        else:  # pragma: no cover - the assertion below documents the released set
            raise AssertionError(task_type)

        evaluation = evaluate_saved_artifact(
            task=task,
            task_type=task_type,
            slot=slot,
            repo_root=ROOT,
        )
        assert evaluation.expected_verdict == "pass", task["task_id"]

    assert counts == {
        "code_analysis": 50,
        "record_extraction": 50,
        "data_search": 50,
    }
