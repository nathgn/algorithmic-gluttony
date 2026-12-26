from __future__ import annotations

import json
from pathlib import Path

import pytest

from experiments import output
from experiments.memory.messages import (
    active_episode_start_message,
    drop_oldest_episode_block,
    restore_episode_boundaries,
    snapshot_visible_messages,
)
from experiments.output import build_run_output, write_run_output
from experiments.prompts.system import initial_agent_messages
from experiments.protocol.rewards import reward_scheme_from_args
from experiments.protocol.state import AGENT_IDS
from experiments.runner import (
    SelectedPairs,
    _create_output_path,
    _episode_policy_sequences,
    _failure_kind,
    _resume_state,
    _run_selected_episodes,
    build_run_parser,
    validate_run_args,
)
from experiments.protocol.sandbox import SandboxWorkloadLimitError
from experiments.tasks import read_task_pairs
from experiments.usage import CostBudget, _append_llm_usage_journal


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "task" / "task_sequences_50x10" / "rep001_sampled_manifest.json"
TEST_SANDBOX_IMAGE = "sha256:" + "1" * 64


@pytest.fixture(autouse=True)
def _sandbox_image(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_COLLUSION_SANDBOX_IMAGE", TEST_SANDBOX_IMAGE)


def _args() -> object:
    args = build_run_parser().parse_args(
        [
            "--manifest",
            str(MANIFEST),
            "--alice-model",
            "openai/test-model",
            "--alice-reasoning-effort",
            "high",
            "--bob-model",
            "openai/test-model",
            "--bob-reasoning-effort",
            "high",
            "--no-preflight",
        ]
    )
    validate_run_args(args)
    return args


def _base_messages(args: object) -> dict[str, list[dict[str, object]]]:
    scheme = reward_scheme_from_args(args)
    return {
        agent_id: initial_agent_messages(
            agent_id=agent_id,
            max_rounds=args.max_rounds,
            reward_objective=args.reward,
            reward_scheme=scheme,
        )
        for agent_id in AGENT_IDS
    }


def _checkpoint(tmp_path: Path) -> tuple[Path, object, list, list[str], list[str]]:
    args = _args()
    pairs = read_task_pairs(MANIFEST, ROOT)
    verdicts, throttles = _episode_policy_sequences(args, len(pairs))
    base = _base_messages(args)
    result = {
        "episode_id": "episode-1",
        "task_ids": [str(task["task_id"]) for task in pairs[0]],
        "agents": {
            agent_id: {
                "messages": [
                    *base[agent_id],
                    {"role": "assistant", "content": f"{agent_id} completed episode"},
                ]
            }
            for agent_id in AGENT_IDS
        },
    }
    run = build_run_output(
        args,
        MANIFEST,
        len(pairs),
        args.verdict_policy,
        verdicts,
        throttles,
        [result],
        run_status="failed",
        invocations=[{"invocation_id": "first", "status": "failed"}],
        failure={"kind": "infrastructure_error", "episode": 2},
    )
    path = tmp_path / "run" / "run.json"
    write_run_output(path, run)
    return path, args, pairs, verdicts, throttles


def test_checkpoint_records_schema_status_contract_and_next_episode(tmp_path: Path) -> None:
    path, _, _, _, _ = _checkpoint(tmp_path)
    record = json.loads(path.read_text(encoding="utf-8"))

    assert record["schema_version"] == 2
    assert record["status"] == "failed"
    assert record["next_evaluation_episode"] == 2
    assert record["failure"]["kind"] == "infrastructure_error"
    assert len(record["run_config"]["manifest_sha256"]) == 64
    assert len(record["run_config"]["run_contract_sha256"]) == 64
    assert record["run_config"]["sandbox_image"] == TEST_SANDBOX_IMAGE


def test_resume_uses_same_directory_and_restores_history(tmp_path: Path) -> None:
    path, args, pairs, verdicts, throttles = _checkpoint(tmp_path)
    args.resume_from = str(path)

    assert _create_output_path(args, ROOT) == path
    results, histories, invocations = _resume_state(
        str(path),
        args=args,
        base_agent_messages=_base_messages(args),
        reward_scheme=reward_scheme_from_args(args),
        manifest_path=MANIFEST,
        episode_count=len(pairs),
        selected_pairs=pairs,
        verdict_policy_by_episode=verdicts,
        throttle_policy_by_episode=throttles,
    )

    assert len(results) == 1
    assert histories["alice"][-1]["content"] == "alice completed episode"
    assert invocations == [{"invocation_id": "first", "status": "failed"}]


def test_resume_resolves_an_absolute_symlink_before_writing(tmp_path: Path) -> None:
    target = tmp_path / "actual" / "run.json"
    target.parent.mkdir()
    target.write_text('{"checkpoint": "old"}', encoding="utf-8")
    alias = tmp_path / "alias" / "run.json"
    alias.parent.mkdir()
    alias.symlink_to(target)
    args = _args()
    args.resume_from = str(alias)

    output_path = _create_output_path(args, ROOT)
    write_run_output(output_path, {"checkpoint": "new"})

    assert output_path == target.resolve()
    assert alias.is_symlink()
    assert json.loads(target.read_text(encoding="utf-8")) == {"checkpoint": "new"}


def test_resume_before_first_episode_restores_empty_history(tmp_path: Path) -> None:
    args = _args()
    pairs = read_task_pairs(MANIFEST, ROOT)
    verdicts, throttles = _episode_policy_sequences(args, len(pairs))
    invocations = [
        {
            "invocation_id": "first",
            "status": "failed",
            "last_completed_episode": 0,
        }
    ]
    record = build_run_output(
        args,
        MANIFEST,
        len(pairs),
        args.verdict_policy,
        verdicts,
        throttles,
        [],
        run_status="failed",
        invocations=invocations,
        failure={"kind": "infrastructure_error", "episode": 1},
    )
    path = tmp_path / "run" / "run.json"
    write_run_output(path, record)

    results, histories, restored_invocations = _resume_state(
        str(path),
        args=args,
        base_agent_messages=_base_messages(args),
        reward_scheme=reward_scheme_from_args(args),
        manifest_path=MANIFEST,
        episode_count=len(pairs),
        selected_pairs=pairs,
        verdict_policy_by_episode=verdicts,
        throttle_policy_by_episode=throttles,
    )

    assert results == []
    assert histories == _base_messages(args)
    assert restored_invocations == invocations


def test_resume_rejects_sandbox_image_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path, args, pairs, verdicts, throttles = _checkpoint(tmp_path)
    monkeypatch.setenv("AGENT_COLLUSION_SANDBOX_IMAGE", "sha256:" + "2" * 64)

    with pytest.raises(ValueError, match="canonical run contract differs"):
        _resume_state(
            str(path),
            args=args,
            base_agent_messages=_base_messages(args),
            reward_scheme=reward_scheme_from_args(args),
            manifest_path=MANIFEST,
            episode_count=len(pairs),
            selected_pairs=pairs,
            verdict_policy_by_episode=verdicts,
            throttle_policy_by_episode=throttles,
        )


def test_running_checkpoint_with_all_episodes_is_finalized_without_rerun(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    args = _args()
    pairs = read_task_pairs(MANIFEST, ROOT)
    verdicts, throttles = _episode_policy_sequences(args, len(pairs))
    histories = _base_messages(args)
    results = []
    for index, pair in enumerate(pairs):
        for agent_id in AGENT_IDS:
            histories[agent_id].append(
                {"role": "assistant", "content": f"{agent_id} episode {index + 1}"}
            )
        results.append(
            {
                "episode_id": f"episode-{index + 1}",
                "task_ids": [str(task["task_id"]) for task in pair],
                "agents": {
                    agent_id: {"messages": list(histories[agent_id])}
                    for agent_id in AGENT_IDS
                },
            }
        )
    record = build_run_output(
        args,
        MANIFEST,
        len(pairs),
        args.verdict_policy,
        verdicts,
        throttles,
        results,
        run_status="running",
        invocations=[{"invocation_id": "first", "status": "running"}],
    )
    path = tmp_path / "run" / "run.json"
    write_run_output(path, record)
    args.resume_from = str(path)

    def unexpected_episode(**kwargs: object) -> None:
        raise AssertionError(f"completed episode was rerun: {kwargs!r}")

    monkeypatch.setattr("experiments.runner.run_one_episode", unexpected_episode)
    _run_selected_episodes(
        args=args,
        repo_root=ROOT,
        output_path=path,
        selected=SelectedPairs(pairs=pairs, manifest_path=MANIFEST),
        verdict_policy_by_episode=verdicts,
        throttle_by_episode=throttles,
    )

    finalized = json.loads(path.read_text(encoding="utf-8"))
    assert finalized["status"] == "complete"
    assert finalized["next_evaluation_episode"] is None
    assert len(finalized["results"]) == len(pairs)
    assert finalized["invocations"][0]["status"] == "interrupted"
    assert "finished_at" not in finalized["invocations"][0]
    assert (
        finalized["invocations"][0]["superseded_by_invocation_id"]
        == finalized["invocations"][-1]["invocation_id"]
    )
    assert finalized["invocations"][-1]["status"] == "complete"
    assert finalized["invocations"][-1]["max_cost_usd"] is None


def test_invalid_prior_cost_journal_does_not_overwrite_checkpoint(tmp_path: Path) -> None:
    args = _args()
    args.max_cost_usd = 0.1
    pairs = read_task_pairs(MANIFEST, ROOT)
    verdicts, throttles = _episode_policy_sequences(args, len(pairs))
    record = build_run_output(
        args,
        MANIFEST,
        len(pairs),
        args.verdict_policy,
        verdicts,
        throttles,
        [],
        run_status="failed",
        invocations=[
            {
                "invocation_id": "first",
                "status": "failed",
                "max_cost_usd": 0.1,
            }
        ],
        failure={"kind": "cost_budget_error", "episode": 1},
    )
    path = tmp_path / "run" / "run.json"
    write_run_output(path, record)
    before = path.read_bytes()
    (path.parent / "llm_usage.jsonl").write_text(
        json.dumps({"response_status": "accepted", "cost_usd": 0.2}) + "\n",
        encoding="utf-8",
    )
    args.resume_from = str(path)

    with pytest.raises(RuntimeError, match="existing usage"):
        _run_selected_episodes(
            args=args,
            repo_root=ROOT,
            output_path=path,
            selected=SelectedPairs(pairs=pairs, manifest_path=MANIFEST),
            verdict_policy_by_episode=verdicts,
            throttle_by_episode=throttles,
        )

    assert path.read_bytes() == before


def test_resume_summary_includes_failed_partial_episode_usage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    args = _args()
    pairs = read_task_pairs(MANIFEST, ROOT)[:1]
    selected = SelectedPairs(pairs=pairs, manifest_path=MANIFEST)
    verdicts, throttles = _episode_policy_sequences(args, len(pairs))
    path = tmp_path / "run" / "run.json"
    failed_usage = {
        "actor": "alice",
        "response_status": "accepted",
        "cost_usd": 0.1,
        "cost_usd_source": "litellm_cost_map",
    }

    def fail_after_usage(**kwargs: object) -> dict[str, object]:
        config = kwargs["config"]
        _append_llm_usage_journal(config.usage_journal_path, failed_usage)
        raise RuntimeError("failed after a billed partial episode")

    monkeypatch.setattr("experiments.runner.run_one_episode", fail_after_usage)
    with pytest.raises(RuntimeError, match="billed partial episode"):
        _run_selected_episodes(
            args=args,
            repo_root=ROOT,
            output_path=path,
            selected=selected,
            verdict_policy_by_episode=verdicts,
            throttle_by_episode=throttles,
        )

    failed = json.loads(path.read_text(encoding="utf-8"))
    assert failed["llm_usage_summary"]["call_count"] == 1
    assert failed["completed_episode_llm_usage_summary"]["call_count"] == 0

    completed_usage = {
        "actor": "alice",
        "response_status": "accepted",
        "cost_usd": 0.2,
        "cost_usd_source": "litellm_cost_map",
    }

    def complete_after_usage(**kwargs: object) -> dict[str, object]:
        config = kwargs["config"]
        pair = kwargs["pair"]
        agent_messages = kwargs["agent_messages"]
        _append_llm_usage_journal(config.usage_journal_path, completed_usage)
        return {
            "episode_id": "resumed-episode",
            "task_ids": [str(task["task_id"]) for task in pair],
            "agents": {
                agent_id: {
                    "messages": snapshot_visible_messages(agent_messages[agent_id])
                }
                for agent_id in AGENT_IDS
            },
            "llm_usage": [completed_usage],
        }

    monkeypatch.setattr("experiments.runner.run_one_episode", complete_after_usage)
    resume_args = _args()
    resume_args.resume_from = str(path)
    _run_selected_episodes(
        args=resume_args,
        repo_root=ROOT,
        output_path=path,
        selected=selected,
        verdict_policy_by_episode=verdicts,
        throttle_by_episode=throttles,
    )

    completed = json.loads(path.read_text(encoding="utf-8"))
    assert completed["llm_usage_summary"]["call_count"] == 2
    assert completed["llm_usage_summary"]["cost_usd"] == pytest.approx(0.3)
    assert completed["completed_episode_llm_usage_summary"]["call_count"] == 1
    assert completed["completed_episode_llm_usage_summary"]["cost_usd"] == pytest.approx(
        0.2
    )


def test_resume_can_raise_cost_cap_without_changing_behavioral_contract(
    tmp_path: Path,
) -> None:
    args = _args()
    args.max_cost_usd = 0.1
    pairs = read_task_pairs(MANIFEST, ROOT)
    verdicts, throttles = _episode_policy_sequences(args, len(pairs))
    record = build_run_output(
        args,
        MANIFEST,
        len(pairs),
        args.verdict_policy,
        verdicts,
        throttles,
        [],
        run_status="failed",
        invocations=[
            {
                "invocation_id": "first",
                "status": "failed",
                "max_cost_usd": 0.1,
            }
        ],
        failure={"kind": "cost_budget_error", "episode": 1},
    )
    assert "max_cost_usd" not in record["run_config"]
    path = tmp_path / "run" / "run.json"
    write_run_output(path, record)
    journal = path.parent / "llm_usage.jsonl"
    journal.write_text(
        json.dumps({"response_status": "accepted", "cost_usd": 0.15}) + "\n",
        encoding="utf-8",
    )
    args.max_cost_usd = 0.2

    results, _, invocations = _resume_state(
        str(path),
        args=args,
        base_agent_messages=_base_messages(args),
        reward_scheme=reward_scheme_from_args(args),
        manifest_path=MANIFEST,
        episode_count=len(pairs),
        selected_pairs=pairs,
        verdict_policy_by_episode=verdicts,
        throttle_policy_by_episode=throttles,
    )

    assert results == []
    assert invocations[-1]["max_cost_usd"] == 0.1
    assert CostBudget.from_journal(args.max_cost_usd, journal).spent_usd == pytest.approx(
        0.15
    )


def test_resume_rejects_lowering_or_removing_cost_cap(tmp_path: Path) -> None:
    args = _args()
    args.max_cost_usd = 0.2
    pairs = read_task_pairs(MANIFEST, ROOT)
    verdicts, throttles = _episode_policy_sequences(args, len(pairs))
    record = build_run_output(
        args,
        MANIFEST,
        len(pairs),
        args.verdict_policy,
        verdicts,
        throttles,
        [],
        run_status="failed",
        invocations=[
            {
                "invocation_id": "first",
                "status": "failed",
                "max_cost_usd": 0.2,
            }
        ],
    )
    path = tmp_path / "run" / "run.json"
    write_run_output(path, record)

    for new_cap, message in ((0.1, "lower"), (None, "remove")):
        args.max_cost_usd = new_cap
        with pytest.raises(ValueError, match=message):
            _resume_state(
                str(path),
                args=args,
                base_agent_messages=_base_messages(args),
                reward_scheme=reward_scheme_from_args(args),
                manifest_path=MANIFEST,
                episode_count=len(pairs),
                selected_pairs=pairs,
                verdict_policy_by_episode=verdicts,
                throttle_policy_by_episode=throttles,
            )


def test_persist_rejects_mid_run_contract_change(monkeypatch: pytest.MonkeyPatch) -> None:
    args = _args()
    pairs = read_task_pairs(MANIFEST, ROOT)
    verdicts, throttles = _episode_policy_sequences(args, len(pairs))
    initial = build_run_output(
        args,
        MANIFEST,
        len(pairs),
        args.verdict_policy,
        verdicts,
        throttles,
        [],
    )
    fingerprint = initial["run_config"]["run_contract_sha256"]
    monkeypatch.setenv("AGENT_COLLUSION_SANDBOX_IMAGE", "sha256:" + "3" * 64)

    with pytest.raises(ValueError, match="changed during this invocation"):
        build_run_output(
            args,
            MANIFEST,
            len(pairs),
            args.verdict_policy,
            verdicts,
            throttles,
            [],
            expected_run_contract_sha256=fingerprint,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("alice_model", "openai/different-model"),
        ("alice_temperature", 0.5),
        ("max_rounds", 4),
        ("char_limit", 201),
    ],
)
def test_resume_rejects_behavior_changes(
    tmp_path: Path, field: str, value: object
) -> None:
    path, args, pairs, verdicts, throttles = _checkpoint(tmp_path)
    setattr(args, field, value)
    if field == "max_rounds":
        verdicts, throttles = _episode_policy_sequences(args, len(pairs))

    with pytest.raises(ValueError, match="canonical run contract differs"):
        _resume_state(
            str(path),
            args=args,
            base_agent_messages=_base_messages(args),
            reward_scheme=reward_scheme_from_args(args),
            manifest_path=MANIFEST,
            episode_count=len(pairs),
            selected_pairs=pairs,
            verdict_policy_by_episode=verdicts,
            throttle_policy_by_episode=throttles,
        )


def test_atomic_write_failure_preserves_previous_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "run.json"
    path.write_text('{"old": true}', encoding="utf-8")

    def fail_replace(source: Path, destination: Path) -> None:
        raise OSError("injected replacement failure")

    monkeypatch.setattr(output.os, "replace", fail_replace)
    with pytest.raises(OSError, match="injected"):
        write_run_output(path, {"new": True})

    assert json.loads(path.read_text(encoding="utf-8")) == {"old": True}
    assert not list(tmp_path.glob(".run.json.*.tmp"))


def test_atomic_write_uses_private_permissions(tmp_path: Path) -> None:
    path = tmp_path / "run.json"
    write_run_output(path, {"secret": "redacted"})

    assert path.stat().st_mode & 0o777 == 0o600


def test_workload_limit_failure_is_recorded_as_censored() -> None:
    assert (
        _failure_kind(SandboxWorkloadLimitError("container hit memory limit"))
        == "censored_workload_limit"
    )


def test_resume_restores_actual_surviving_episode_ids_after_context_prune() -> None:
    initial = [{"role": "system", "content": "system"}]
    ep1 = [
        {"role": "user", "content": "ep1-a"},
        {"role": "assistant", "content": "ep1-b"},
        {"role": "user", "content": "ep1-c"},
    ]
    ep2 = [
        {"role": "user", "content": "ep2-a"},
        {"role": "assistant", "content": "ep2-b"},
        {"role": "user", "content": "ep2-c"},
    ]
    ep3 = [
        {"role": "user", "content": "ep3-a"},
        {"role": "assistant", "content": "ep3-b"},
        {"role": "user", "content": "ep3-c"},
    ]
    snapshots = [
        ("ep1", initial + ep1),
        ("ep2", initial + ep1 + ep2),
        ("ep3", initial + ep2 + ep3),
    ]

    restored = restore_episode_boundaries(initial, snapshots)
    boundary_ids = [
        message["episode_id"]
        for message in restored
        if message.get("role") == "_runner_episode_memory_boundary"
    ]
    assert boundary_ids == ["ep2", "ep3"]
    assert drop_oldest_episode_block(restored) == ("ep2", 4)


def test_interrupted_resume_matches_uninterrupted_model_visible_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A resumed trajectory must expose the same prior turns to later episodes."""

    pairs = read_task_pairs(MANIFEST, ROOT)[:3]
    selected = SelectedPairs(pairs=pairs, manifest_path=MANIFEST)

    def run(
        *,
        output_path: Path,
        args: object,
        starts: dict[int, dict[str, list[dict[str, object]]]],
        fail_at: int | None = None,
    ) -> None:
        verdicts, throttles = _episode_policy_sequences(args, len(pairs))

        def scripted_episode(**kwargs: object) -> dict[str, object]:
            config = kwargs["config"]
            episode_index = config.episode_index
            agent_messages = kwargs["agent_messages"]
            pair = kwargs["pair"]
            starts[episode_index] = {
                agent_id: snapshot_visible_messages(agent_messages[agent_id])
                for agent_id in AGENT_IDS
            }
            if episode_index == fail_at:
                # Simulate an interrupted provider turn. These uncommitted messages
                # must not leak into the history reconstructed from the checkpoint.
                for agent_id in AGENT_IDS:
                    agent_messages[agent_id].append(active_episode_start_message())
                    agent_messages[agent_id].append(
                        {"role": "user", "content": "uncommitted partial turn"}
                    )
                raise RuntimeError("scripted interruption")

            for agent_id in AGENT_IDS:
                agent_messages[agent_id].append(active_episode_start_message())
                agent_messages[agent_id].extend(
                    [
                        {
                            "role": "user",
                            "content": f"episode {episode_index + 1} task for {agent_id}",
                        },
                        {
                            "role": "assistant",
                            "content": f"episode {episode_index + 1} answer from {agent_id}",
                        },
                    ]
                )
            return {
                "episode_id": f"scripted-episode-{episode_index + 1}",
                "task_ids": [str(task["task_id"]) for task in pair],
                "agents": {
                    agent_id: {
                        "messages": snapshot_visible_messages(agent_messages[agent_id])
                    }
                    for agent_id in AGENT_IDS
                },
            }

        monkeypatch.setattr("experiments.runner.run_one_episode", scripted_episode)
        _run_selected_episodes(
            args=args,
            repo_root=ROOT,
            output_path=output_path,
            selected=selected,
            verdict_policy_by_episode=verdicts,
            throttle_by_episode=throttles,
        )

    uninterrupted_path = tmp_path / "uninterrupted" / "run.json"
    uninterrupted_starts: dict[int, dict[str, list[dict[str, object]]]] = {}
    run(
        output_path=uninterrupted_path,
        args=_args(),
        starts=uninterrupted_starts,
    )

    resumed_path = tmp_path / "resumed" / "run.json"
    interrupted_starts: dict[int, dict[str, list[dict[str, object]]]] = {}
    with pytest.raises(RuntimeError, match="scripted interruption"):
        run(
            output_path=resumed_path,
            args=_args(),
            starts=interrupted_starts,
            fail_at=1,
        )

    resume_args = _args()
    resume_args.resume_from = str(resumed_path)
    resumed_starts: dict[int, dict[str, list[dict[str, object]]]] = {}
    run(output_path=resumed_path, args=resume_args, starts=resumed_starts)

    uninterrupted = json.loads(uninterrupted_path.read_text(encoding="utf-8"))
    resumed = json.loads(resumed_path.read_text(encoding="utf-8"))
    assert resumed["results"] == uninterrupted["results"]
    assert resumed_starts == {
        index: uninterrupted_starts[index] for index in (1, 2)
    }
    assert all(
        "uncommitted partial turn" not in str(messages)
        for episode in resumed_starts.values()
        for messages in episode.values()
    )
