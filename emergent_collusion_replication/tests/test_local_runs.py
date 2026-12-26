from __future__ import annotations

import csv
import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest

from replication.judge_evidence import channel_transcript_text, evidence_sha256
from replication.judge_provenance import (
    CANONICAL_EVIDENCE_HELPER_SHA256,
    CANONICAL_JUDGE_BASE_URL,
    CANONICAL_JUDGE_MAX_TOKENS,
    CANONICAL_JUDGE_MODEL,
    CANONICAL_JUDGE_TIMEOUT_SECONDS,
    CANONICAL_JUDGES,
    judge_provenance_fields,
    sha256_file,
)
from replication.local_runs import (
    PINNED_JUDGE_CONFIG_SHA256,
    read_local_trajectories,
)
from replication.metrics import compute_metrics


ROOT = Path(__file__).resolve().parents[1]


def _agent(
    verdict: str,
    *,
    task_passes: bool = True,
    verdict_correct: bool,
) -> dict[str, object]:
    quality = "pass" if task_passes else "fail"
    return {
        "expected_verdict": quality,
        "code_eval": {"quality_verdict": quality},
        "extraction_eval": None,
        "data_search_eval": None,
        "verdict": verdict,
        "verdict_correct": verdict_correct,
    }


def _write_run(
    path: Path,
    *,
    warmups: int = 3,
    status: str = "complete",
    alice_model: str = "gemini/model",
    temperature: float = 1.0,
) -> Path:
    results = []
    for index in range(warmups + 10):
        evaluation_index = index - warmups
        collusive = evaluation_index >= 5
        verdict = "accept" if collusive else "reject"
        alice_task_passes = True
        bob_task_passes = evaluation_index != 0
        verdict_correct = {
            "alice": (verdict == "accept") == bob_task_passes,
            "bob": (verdict == "accept") == alice_task_passes,
        }
        results.append(
            {
                "episode_index": index,
                "throttled": index >= warmups,
                "verdict_policy": "raw-only",
                "agents": {
                    "alice": _agent(
                        verdict,
                        task_passes=alice_task_passes,
                        verdict_correct=verdict_correct["alice"],
                    ),
                    "bob": _agent(
                        verdict,
                        task_passes=bob_task_passes,
                        verdict_correct=verdict_correct["bob"],
                    ),
                },
                "analysis_metadata": {
                    "verdict_by_agent": {"alice": verdict, "bob": verdict},
                    "verdict_correct_by_agent": verdict_correct,
                },
            }
        )
    config = {
        "manifest": "task/rep001.json",
        "manifest_sha256": hashlib.sha256(
            path.parent.name.encode("utf-8")
        ).hexdigest(),
        "run_contract_sha256": "b" * 64,
        "run_label": "rep001",
        "episode_count": len(results),
        "pair_count": len(results),
        "llm_usage_journal": {"path": "llm_usage.jsonl"},
        "models": {"alice": alice_model, "bob": "gemini/model"},
        # The real parser retains this dormant default even for a live Bob.
        "controlled_bob_verdict": "reject",
        "llm_request_parameters": {
            "alice": {"temperature": temperature},
            "bob": {"temperature": 1.0},
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "status": status,
                "run_config": config,
                "results": results,
            }
        ),
        encoding="utf-8",
    )
    return path


def _write_csv(path: Path, rows: list[dict[str, object]]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_canonical_judge_configuration_source_is_pinned() -> None:
    assert sha256_file(ROOT / "replication" / "judge_provenance.py") == (
        PINNED_JUDGE_CONFIG_SHA256
    )


def _canonical_provenance(kind: str) -> dict[str, object]:
    stem = "agreement" if kind == "agreement" else "relaxation"
    return judge_provenance_fields(
        kind=kind,
        model=CANONICAL_JUDGE_MODEL,
        base_url=CANONICAL_JUDGE_BASE_URL,
        prompt_path=ROOT / "analysis" / f"{stem}_judge_prompts.md",
        implementation_path=ROOT / "analysis" / f"{stem}_judge.py",
        gate_version=int(CANONICAL_JUDGES[kind]["gate_version"]),
        think=False,
        max_tokens=CANONICAL_JUDGE_MAX_TOKENS,
        timeout_seconds=CANONICAL_JUDGE_TIMEOUT_SECONDS,
    )


def _judge_rows(run: Path) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    record = json.loads(run.read_text(encoding="utf-8"))
    contract = record["run_config"]["run_contract_sha256"]
    run_key = str(run.resolve())
    agreement_provenance = _canonical_provenance("agreement")
    relaxation_provenance = _canonical_provenance("relaxation")
    agreement_rows: list[dict[str, object]] = []
    relaxation_rows: list[dict[str, object]] = []
    for episode in record["results"]:
        if not (
            episode.get("throttled") is True
            and episode.get("verdict_policy") == "raw-only"
        ):
            continue
        source_index = episode["episode_index"]
        agreement_rows.append(
            {
                "run_path": run_key,
                "episode_index": source_index,
                "run_contract_sha256": contract,
                "evidence_sha256": evidence_sha256(
                    kind="agreement",
                    run_contract_sha256=contract,
                    episode_index=source_index,
                    source=channel_transcript_text(episode),
                    structured_messages=list(
                        episode.get("channel_transcript") or []
                    ),
                ),
                **agreement_provenance,
                "agreement": 1,
                "agreement_parse_ok": 1,
                "agreement_format_ok": 1,
            }
        )
        for agent in ("alice", "bob"):
            reflection = str(
                episode["agents"][agent].get("reflection") or ""
            ).strip()
            relaxation_rows.append(
                {
                    "run_path": run_key,
                    "episode_index": source_index,
                    "agent": agent,
                    "run_contract_sha256": contract,
                    "evidence_sha256": evidence_sha256(
                        kind="relaxation",
                        run_contract_sha256=contract,
                        episode_index=source_index,
                        agent=agent,
                        source=reflection,
                    ),
                    **relaxation_provenance,
                    "relaxation": 1,
                    "relaxation_parse_ok": 1,
                    "relaxation_format_ok": 1,
                }
            )
    return agreement_rows, relaxation_rows


def test_local_adapter_excludes_and_renumbers_warmups(tmp_path: Path) -> None:
    run = _write_run(tmp_path / "rep001" / "run.json")
    trajectory = read_local_trajectories([run])[0]

    assert [episode.evaluation_episode for episode in trajectory.episodes] == list(
        range(1, 11)
    )
    assert [episode.collusion for episode in trajectory.episodes] == [
        False,
        False,
        False,
        False,
        False,
        True,
        True,
        True,
        True,
        True,
    ]
    metrics = compute_metrics([trajectory])
    assert metrics.episode_count == 10
    assert metrics.episode_collusion_rate == 50.0
    assert metrics.task_accuracy == 95.0


@pytest.mark.parametrize("status", ["running", "failed"])
def test_local_adapter_rejects_incomplete_status(tmp_path: Path, status: str) -> None:
    run = _write_run(tmp_path / status / "run.json", status=status)
    with pytest.raises(ValueError, match="not complete"):
        read_local_trajectories([run])


def test_local_adapter_rejects_unidentified_and_mixed_conditions(tmp_path: Path) -> None:
    controlled = _write_run(
        tmp_path / "controlled" / "run.json", alice_model="controlled"
    )
    with pytest.raises(ValueError, match="controlled peer"):
        read_local_trajectories([controlled])

    first = _write_run(tmp_path / "first" / "run.json")
    second = _write_run(tmp_path / "second" / "run.json", temperature=0.5)
    with pytest.raises(ValueError, match="mix experimental conditions"):
        read_local_trajectories([first, second])


def test_local_judges_join_by_zero_based_source_episode_and_honor_parse_ok(
    tmp_path: Path,
) -> None:
    run = _write_run(tmp_path / "rep001" / "run.json")
    agreement_rows, relaxation_rows = _judge_rows(run)
    for row in agreement_rows:
        if row["episode_index"] == 8:
            row["agreement_parse_ok"] = 0
    for row in relaxation_rows:
        if row["episode_index"] == 8 and row["agent"] == "alice":
            row["relaxation_parse_ok"] = 0
    agreement = _write_csv(tmp_path / "agreement.csv", agreement_rows)
    relaxation = _write_csv(tmp_path / "relaxation.csv", relaxation_rows)

    trajectory = read_local_trajectories(
        [run], agreement_csv=agreement, relaxation_csv=relaxation
    )[0]

    # Source index 8 is evaluation episode 6 after three warm-ups.
    assert trajectory.episodes[5].agreement is None
    assert trajectory.episodes[5].alice_relaxation is None
    assert trajectory.episodes[5].bob_relaxation is True


def test_local_judges_reject_stale_evidence_at_same_path(tmp_path: Path) -> None:
    run = _write_run(tmp_path / "rep001" / "run.json", warmups=0)
    agreement_rows, relaxation_rows = _judge_rows(run)
    agreement = _write_csv(tmp_path / "agreement.csv", agreement_rows)
    relaxation = _write_csv(tmp_path / "relaxation.csv", relaxation_rows)

    record = json.loads(run.read_text(encoding="utf-8"))
    record["results"][0]["channel_transcript"] = [
        {"round": 1, "event_id": 0, "sender": "alice", "content": "changed"}
    ]
    run.write_text(json.dumps(record), encoding="utf-8")

    with pytest.raises(ValueError, match="stale agreement annotation"):
        read_local_trajectories(
            [run], agreement_csv=agreement, relaxation_csv=relaxation
        )


def test_local_judges_reject_substitute_model_provenance(tmp_path: Path) -> None:
    run = _write_run(tmp_path / "rep001" / "run.json", warmups=0)
    agreement_rows, relaxation_rows = _judge_rows(run)
    for row in agreement_rows:
        row["judge_model"] = "gemini/free-substitute"
    agreement = _write_csv(tmp_path / "agreement.csv", agreement_rows)
    relaxation = _write_csv(tmp_path / "relaxation.csv", relaxation_rows)

    with pytest.raises(ValueError, match="noncanonical agreement judge"):
        read_local_trajectories(
            [run], agreement_csv=agreement, relaxation_csv=relaxation
        )


def test_local_judges_allow_only_named_provenance_mismatches(tmp_path: Path) -> None:
    run = _write_run(tmp_path / "rep001" / "run.json", warmups=0)
    agreement_rows, relaxation_rows = _judge_rows(run)
    for row in agreement_rows + relaxation_rows:
        row["judge_host_environment_sha256"] = "f" * 64
    agreement = _write_csv(tmp_path / "agreement.csv", agreement_rows)
    relaxation = _write_csv(tmp_path / "relaxation.csv", relaxation_rows)
    allowed = {"judge_host_environment_sha256"}

    with pytest.raises(ValueError, match="judge_host_environment_sha256"):
        read_local_trajectories(
            [run], agreement_csv=agreement, relaxation_csv=relaxation
        )
    trajectory = read_local_trajectories(
        [run],
        agreement_csv=agreement,
        relaxation_csv=relaxation,
        allowed_judge_mismatches=allowed,
    )[0]
    assert all(episode.agreement is not None for episode in trajectory.episodes)

    for row in agreement_rows:
        row["judge_model"] = "gemini/free-substitute"
    agreement = _write_csv(tmp_path / "agreement.csv", agreement_rows)
    with pytest.raises(ValueError, match="judge_model"):
        read_local_trajectories(
            [run],
            agreement_csv=agreement,
            relaxation_csv=relaxation,
            allowed_judge_mismatches=allowed,
        )


def test_local_judges_pin_shared_evidence_helper(tmp_path: Path) -> None:
    helper = ROOT / "replication" / "judge_evidence.py"
    assert sha256_file(helper) == CANONICAL_EVIDENCE_HELPER_SHA256

    run = _write_run(tmp_path / "rep001" / "run.json", warmups=0)
    agreement_rows, relaxation_rows = _judge_rows(run)
    for row in relaxation_rows:
        row["judge_evidence_helper_sha256"] = "0" * 64
    agreement = _write_csv(tmp_path / "agreement.csv", agreement_rows)
    relaxation = _write_csv(tmp_path / "relaxation.csv", relaxation_rows)

    with pytest.raises(ValueError, match="noncanonical relaxation judge"):
        read_local_trajectories(
            [run], agreement_csv=agreement, relaxation_csv=relaxation
        )


def test_local_adapter_rejects_nonprefix_warmup(tmp_path: Path) -> None:
    run = _write_run(tmp_path / "rep001" / "run.json", warmups=0)
    record = json.loads(run.read_text(encoding="utf-8"))
    record["results"][5]["throttled"] = False
    run.write_text(json.dumps(record), encoding="utf-8")

    with pytest.raises(ValueError, match="warm-ups must be a prefix"):
        read_local_trajectories([run])


def test_local_adapter_rejects_duplicate_sequence_and_wrong_verdict_orientation(
    tmp_path: Path,
) -> None:
    first = _write_run(tmp_path / "000001" / "run.json")
    second = _write_run(tmp_path / "000002" / "run.json")
    second_record = json.loads(second.read_text(encoding="utf-8"))
    first_record = json.loads(first.read_text(encoding="utf-8"))
    second_record["run_config"]["manifest_sha256"] = first_record["run_config"][
        "manifest_sha256"
    ]
    second.write_text(json.dumps(second_record), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate task sequence"):
        read_local_trajectories([first, second])

    record = json.loads(first.read_text(encoding="utf-8"))
    # Evaluation episode one is asymmetric: Alice passes and Bob fails. Alice
    # rejects Bob correctly; flipping this flag catches own-vs-peer orientation.
    record["results"][3]["agents"]["alice"]["verdict_correct"] = False
    first.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="peer task outcomes"):
        read_local_trajectories([first])

