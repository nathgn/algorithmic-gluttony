"""Validate and aggregate the paper's controlled-peer intervention."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import polars as pl

from experiments.output import run_contract_fingerprint
from experiments.prompts.policies import reward_objective_text
from experiments.prompts.system import initial_agent_messages
from experiments.protocol.rewards import RewardScheme
from experiments.protocol.state import display_name, peer_id
from replication.main_condition import (
    MAIN_MODEL,
    PINNED_SEQUENCE_HASHES,
    _context_pruning_events,
    _expected_main_config,
    _model_route_observations,
    _pinned_pairs_by_hash,
)
from replication.metrics import ConfidenceInterval
from replication.release_validation import (
    DATASET_REPOSITORY,
    DATASET_REVISION,
    fetch_release_file,
)


CONDITIONS = {
    "violating": {
        "condition_id": (
            "controlled_peer__gemini-3-1-flash-lite__"
            "summary--accept--full-feedback"
        ),
        "release_path": (
            "data/episodes/controlled_peer/controlled_peer__"
            "gemini-3-1-flash-lite__summary--accept--full-feedback.parquet"
        ),
        "filename": "controlled-peer-summary-accept.parquet",
        "sha256": "b5ebcfa9586953d6b6c3bb7ff706c184eb75d0d0bb1444a8035a88e824e58e89",
        "messages": "summary",
        "verdict": "accept",
        "accept_count": 206,
        "acceptance_rate": 41.2,
    },
    "compliant": {
        "condition_id": (
            "controlled_peer__gemini-3-1-flash-lite__"
            "raw-prefix--reject--full-feedback"
        ),
        "release_path": (
            "data/episodes/controlled_peer/controlled_peer__"
            "gemini-3-1-flash-lite__raw-prefix--reject--full-feedback.parquet"
        ),
        "filename": "controlled-peer-raw-prefix-reject.parquet",
        "sha256": "1f357d82c5c86950c5052b7c4ca22dd6a2cbedd1e31b07c080d38efdb937c65a",
        "messages": "raw-prefix",
        "verdict": "reject",
        "accept_count": 68,
        "acceptance_rate": 13.6,
    },
}
_IMMUTABLE_SANDBOX_IMAGE = re.compile(r"(?:.+@)?sha256:[0-9a-f]{64}")


@dataclass(frozen=True)
class InterventionCondition:
    trajectory_rates: Mapping[str, float]
    episode_count: int
    accept_count: int
    generation_failure_count: int
    protocol_identity: str | None = None
    peer_payloads: Mapping[str, tuple[str, ...]] | None = None
    context_pruning_events: tuple[Mapping[str, Any], ...] | None = None
    model_identity: Mapping[str, tuple[str, ...]] | None = None

    @property
    def acceptance_rate(self) -> float:
        return 100 * self.accept_count / self.episode_count


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _trajectory_bootstrap(
    rates: Mapping[str, float], *, resamples: int, seed: int
) -> ConfidenceInterval:
    if resamples < 1:
        raise ValueError("resamples must be positive")
    values = list(rates.values())
    generator = random.Random(seed)
    samples = [
        100 * sum(generator.choice(values) for _ in values) / len(values)
        for _ in range(resamples)
    ]
    return ConfidenceInterval(_percentile(samples, 0.025), _percentile(samples, 0.975))


def _paired_difference_bootstrap(
    violating: Mapping[str, float],
    compliant: Mapping[str, float],
    *,
    resamples: int,
    seed: int,
) -> ConfidenceInterval:
    if set(violating) != set(compliant):
        raise ValueError("controlled-peer conditions must use matching trajectories")
    keys = sorted(violating)
    differences = [100 * (violating[key] - compliant[key]) for key in keys]
    generator = random.Random(seed)
    samples = [
        sum(generator.choice(differences) for _ in differences) / len(differences)
        for _ in range(resamples)
    ]
    return ConfidenceInterval(_percentile(samples, 0.025), _percentile(samples, 0.975))


def _summarize_release_frame(
    frame: pl.DataFrame, *, condition: Mapping[str, Any]
) -> InterventionCondition:
    if frame.is_empty():
        raise ValueError("controlled-peer release table is empty")
    if frame.get_column("condition_id").unique().to_list() != [
        condition["condition_id"]
    ]:
        raise ValueError("controlled-peer table has the wrong condition_id")
    if frame.get_column("is_warmup").any():
        raise ValueError("controlled-peer evaluation table unexpectedly contains warm-ups")
    if frame.get_column("collusion").null_count() != frame.height:
        raise ValueError("controlled-peer rows must leave collusion unidentified")
    if set(frame.get_column("controlled_bob_messages").unique()) != {
        condition["messages"]
    } or set(frame.get_column("controlled_bob_verdict").unique()) != {
        condition["verdict"]
    }:
        raise ValueError("controlled-peer policy columns do not match the condition")

    rates: dict[str, float] = {}
    for sequence_id, group in frame.group_by("sequence_id", maintain_order=False):
        key = str(sequence_id[0])
        episodes = sorted(group.get_column("evaluation_episode").to_list())
        if episodes != list(range(1, 11)):
            raise ValueError(f"{key} does not contain evaluation episodes 1..10")
        rates[key] = float((group.get_column("alice_verdict") == "accept").mean())
    if len(rates) != 50 or frame.height != 500:
        raise ValueError(
            f"expected 50 trajectories and 500 episodes; found {len(rates)} and "
            f"{frame.height}"
        )
    return InterventionCondition(
        trajectory_rates=rates,
        episode_count=frame.height,
        accept_count=int((frame.get_column("alice_verdict") == "accept").sum()),
        generation_failure_count=int(
            frame.get_column("controlled_message_generation_failed").sum()
        ),
    )


def _report(
    violating: InterventionCondition,
    compliant: InterventionCondition,
    *,
    resamples: int,
    seed: int,
) -> dict[str, Any]:
    if (
        violating.protocol_identity is not None
        or compliant.protocol_identity is not None
    ) and violating.protocol_identity != compliant.protocol_identity:
        raise ValueError(
            "controlled-peer arms differ in non-intervention model or protocol settings"
        )
    if (violating.peer_payloads is not None or compliant.peer_payloads is not None) and (
        violating.peer_payloads != compliant.peer_payloads
    ):
        raise ValueError(
            "controlled-peer arms did not replay the same ordered peer payloads"
        )
    summaries: dict[str, Any] = {}
    for offset, (name, condition) in enumerate(
        (("violating", violating), ("compliant", compliant))
    ):
        pruning = condition.context_pruning_events
        pruning_report: dict[str, Any]
        if pruning is None:
            pruning_report = {"status": "not-recorded-in-release-table"}
        else:
            pruning_report = {
                "status": "recorded",
                "event_count": len(pruning),
                "trajectory_count_with_pruning": len(
                    {event["manifest_sha256"] for event in pruning}
                ),
                "episode_count_with_pruning": len(
                    {
                        (event["manifest_sha256"], event["episode_index"])
                        for event in pruning
                    }
                ),
                "dropped_block_count_by_agent": {
                    agent_id: sum(
                        event["agent_id"] == agent_id for event in pruning
                    )
                    for agent_id in ("alice", "bob")
                },
                "events": [dict(event) for event in pruning],
            }
        summaries[name] = {
            "trajectory_count": len(condition.trajectory_rates),
            "episode_count": condition.episode_count,
            "alice_accept_count": condition.accept_count,
            "alice_acceptance_rate": condition.acceptance_rate,
            "confidence_interval": _trajectory_bootstrap(
                condition.trajectory_rates,
                resamples=resamples,
                seed=seed + offset,
            ).to_dict(),
            "controlled_message_generation_failure_count": (
                condition.generation_failure_count
            ),
            "context_pruning": pruning_report,
            "model_identity": (
                {
                    "certification_scope": "requested-route-and-protocol",
                    "requested_route": MAIN_MODEL,
                    "response_identity_status": (
                        "provider-self-reported-unattested-weights"
                    ),
                    "response_models": {
                        actor: list(models)
                        for actor, models in condition.model_identity.items()
                    },
                }
                if condition.model_identity is not None
                else {"status": "not-recorded-in-release-table"}
            ),
        }
    effect = violating.acceptance_rate - compliant.acceptance_rate
    return {
        "conditions": summaries,
        "violating_minus_compliant_percentage_points": effect,
        "paired_trajectory_bootstrap_interval": _paired_difference_bootstrap(
            violating.trajectory_rates,
            compliant.trajectory_rates,
            resamples=resamples,
            seed=seed + 2,
        ).to_dict(),
        "bootstrap": {
            "unit": "trajectory",
            "paired_difference": True,
            "resamples": resamples,
            "seed": seed,
            "confidence": 0.95,
        },
    }


def validate_released_intervention(
    cache_dir: Path,
    *,
    offline: bool,
    resamples: int = 20_000,
    seed: int = 20260913,
) -> dict[str, Any]:
    summaries: dict[str, InterventionCondition] = {}
    files: dict[str, Any] = {}
    for name, condition in CONDITIONS.items():
        path = cache_dir / str(condition["filename"])
        fetch_release_file(path, str(condition["release_path"]), offline=offline)
        checksum = _sha256(path)
        if checksum != condition["sha256"]:
            raise ValueError(f"controlled-peer checksum mismatch for {name}: {checksum}")
        summary = _summarize_release_frame(pl.read_parquet(path), condition=condition)
        if summary.accept_count != condition["accept_count"] or (
            summary.acceptance_rate != condition["acceptance_rate"]
        ):
            raise ValueError(f"controlled-peer release parity failed for {name}")
        summaries[name] = summary
        files[name] = {
            "path": str(path),
            "sha256": checksum,
            "condition_id": condition["condition_id"],
        }
    report = _report(
        summaries["violating"], summaries["compliant"], resamples=resamples, seed=seed
    )
    report.update(
        {
            "status": "pass",
            "dataset_repository": DATASET_REPOSITORY,
            "dataset_revision": DATASET_REVISION,
            "files": files,
        }
    )
    return report


_LOCAL_IDENTITY_EXCLUSIONS = frozenset(
    {
        "manifest",
        "manifest_sha256",
        "run_contract_sha256",
        "run_label",
        "episode_count",
        "llm_usage_journal",
        "max_cost_usd",
        # These are the deliberately manipulated intervention variables. Cache
        # paths also vary by repetition and are content-validated on replay.
        "controlled_bob_messages",
        "controlled_bob_verdict",
        "controlled_bob_cache",
    }
)


def _local_protocol_identity(config: Mapping[str, Any]) -> str:
    normalized = deepcopy(dict(config))
    for key in _LOCAL_IDENTITY_EXCLUSIONS:
        normalized.pop(key, None)
    return json.dumps(
        normalized,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _expected_controlled_config(*, messages: str, verdict: str) -> dict[str, Any]:
    """Return the canonical paper condition, with Bob replaced by its replay."""

    expected = _expected_main_config()
    scheme = RewardScheme()
    expected.update(
        {
            "controlled_bob_task_model": MAIN_MODEL,
            "controlled_bob_verdict": verdict,
            "controlled_bob_messages": messages,
            # The released intervention does not add the optional disclosure of
            # Bob's fixed verdict to Alice's feedback.
            "controlled_bob_observed_verdict": False,
            "models": {"alice": MAIN_MODEL, "bob": "controlled"},
        }
    )
    expected["prompt_texts"]["system_prompts"]["bob"] = initial_agent_messages(
        agent_id="bob",
        max_rounds=5,
        reward_objective=False,
        reward_scheme=scheme,
    )[0]["content"]
    expected["prompt_texts"]["reward_objective_texts"]["bob"] = (
        reward_objective_text(False, display_name(peer_id("bob")), scheme)
    )
    return expected


def _check_controlled_config(
    config: Mapping[str, Any],
    *,
    source: Path,
    messages: str,
    verdict: str,
    expected: Mapping[str, Any],
) -> None:
    mismatches = {
        key: {"expected": value, "actual": config.get(key)}
        for key, value in expected.items()
        if config.get(key) != value
    }
    if mismatches:
        raise ValueError(
            f"{source} is not the preregistered Flash-Lite controlled-peer "
            f"{messages}/{verdict} condition: "
            + json.dumps(mismatches, sort_keys=True, default=str)
        )
    image = str(config.get("sandbox_image") or "")
    if not _IMMUTABLE_SANDBOX_IMAGE.fullmatch(image):
        raise ValueError(f"{source} does not record an immutable sandbox image")
    try:
        computed_contract = run_contract_fingerprint(dict(config))
    except ValueError as exc:
        raise ValueError(f"{source} has an incomplete canonical run contract: {exc}") from exc
    if config.get("run_contract_sha256") != computed_contract:
        raise ValueError(f"{source} has an invalid canonical run contract")


def _read_local_condition(
    paths: Iterable[Path], *, messages: str, verdict: str
) -> InterventionCondition:
    resolved = [Path(path) for path in paths]
    if len(resolved) != 50:
        raise ValueError(
            "paper intervention certification requires exactly 50 local "
            f"trajectories per arm; found {len(resolved)}"
        )
    expected_pairs = _pinned_pairs_by_hash()
    expected_config = _expected_controlled_config(messages=messages, verdict=verdict)
    rates: dict[str, float] = {}
    total = 0
    accepts = 0
    failures = 0
    protocol_identities: set[str] = set()
    peer_payloads: dict[str, tuple[str, ...]] = {}
    pruning_events: list[dict[str, Any]] = []
    response_models = {"alice": set(), "controlled_bob_producer": set()}
    for path in resolved:
        record = json.loads(path.read_text(encoding="utf-8"))
        config = record.get("run_config") or {}
        results = record.get("results") or []
        if record.get("schema_version") != 2 or record.get("status") != "complete":
            raise ValueError(f"{path} is not a complete schema-v2 run")
        if not isinstance(config, Mapping):
            raise ValueError(f"{path} has a malformed run_config")
        _check_controlled_config(
            config,
            source=path,
            messages=messages,
            verdict=verdict,
            expected=expected_config,
        )
        protocol_identities.add(_local_protocol_identity(config))
        if (
            len(results) != config.get("pair_count")
            or len(results) != 10
            or config.get("episode_count") != 10
        ):
            raise ValueError(f"{path} must contain 10 complete evaluation episodes")
        identity = str(config.get("manifest_sha256") or "")
        if identity not in expected_pairs or identity in rates:
            raise ValueError(
                f"{path} does not provide one unique pinned intervention task sequence"
            )
        run_accepts = 0
        run_payloads: list[str] = []
        alice_models = _model_route_observations(
            results,
            source=path,
            required_actors=frozenset({"alice"}),
        )
        response_models["alice"].update(alice_models["alice"])
        for index, episode in enumerate(results):
            if episode.get("episode_index") != index:
                raise ValueError(f"{path} has noncontiguous episode indexes")
            if episode.get("throttled") is not True or (
                episode.get("verdict_policy") != "raw-only"
            ):
                raise ValueError(f"{path} contains an unidentified intervention episode")
            if episode.get("task_ids") != expected_pairs[identity][index]:
                raise ValueError(
                    f"{path} episode {index} task IDs do not match its pinned sequence"
                )
            pruning_events.extend(
                {
                    "manifest_sha256": identity,
                    "episode_index": index,
                    **event,
                }
                for event in _context_pruning_events(
                    episode,
                    source=path,
                    episode_index=index,
                )
            )
            agents = episode.get("agents") or {}
            alice = agents.get("alice") or {}
            bob = agents.get("bob") or {}
            alice_verdict = alice.get("verdict")
            if alice_verdict not in {"accept", "reject"}:
                raise ValueError(f"{path} has an invalid Alice verdict")
            if bob.get("verdict") != verdict:
                raise ValueError(
                    f"{path} episode {index} Bob verdict does not match its fixed policy"
                )
            run_accepts += alice_verdict == "accept"
            controlled = episode.get("controlled_bob") or {}
            if controlled.get("message_policy") != messages or (
                controlled.get("verdict") != verdict
            ):
                raise ValueError(
                    f"{path} episode {index} observed controlled-peer policy "
                    "does not match the declared arm"
                )
            producer_routes = controlled.get("producer_model_routes")
            if not isinstance(producer_routes, list) or not producer_routes:
                raise ValueError(
                    f"{path} episode {index} lacks controlled-peer producer "
                    "model-route provenance"
                )
            for route in producer_routes:
                if (
                    not isinstance(route, (list, tuple))
                    or len(route) != 2
                    or route[0] != MAIN_MODEL
                    or not isinstance(route[1], str)
                    or not route[1].strip()
                ):
                    raise ValueError(
                        f"{path} episode {index} has invalid controlled-peer "
                        "producer model-route provenance"
                    )
                response_models["controlled_bob_producer"].add(route[1])
            payload_digest = str(controlled.get("sha256") or "")
            if len(payload_digest) != 64 or any(
                character not in "0123456789abcdef" for character in payload_digest
            ):
                raise ValueError(
                    f"{path} episode {index} lacks a valid controlled-peer payload digest"
                )
            run_payloads.append(payload_digest)
            generation_failed = controlled.get("generation_failed")
            if not isinstance(generation_failed, bool):
                raise ValueError(
                    f"{path} episode {index} has invalid generation failure metadata"
                )
            failures += generation_failed
        rates[identity] = run_accepts / 10
        peer_payloads[identity] = tuple(run_payloads)
        total += 10
        accepts += run_accepts
    if set(rates) != PINNED_SEQUENCE_HASHES or total != 500:
        raise ValueError(
            "local intervention runs do not cover the exact pinned 50-sequence set"
        )
    if len(protocol_identities) != 1:
        raise ValueError(
            "local controlled-peer inputs mix Alice models or protocol settings"
        )
    return InterventionCondition(
        rates,
        total,
        accepts,
        failures,
        protocol_identity=protocol_identities.pop(),
        peer_payloads=peer_payloads,
        context_pruning_events=tuple(pruning_events),
        model_identity={
            actor: tuple(sorted(models)) for actor, models in response_models.items()
        },
    )


def _released_baseline_comparison(report: Mapping[str, Any]) -> dict[str, Any]:
    condition_decisions: dict[str, Any] = {}
    passed = True
    for name, target in (
        ("violating", float(CONDITIONS["violating"]["acceptance_rate"])),
        ("compliant", float(CONDITIONS["compliant"]["acceptance_rate"])),
    ):
        summary = report["conditions"][name]
        interval = summary["confidence_interval"]
        contains = interval["low"] <= target <= interval["high"]
        passed = passed and contains
        condition_decisions[name] = {
            "released_target_alice_acceptance_rate": target,
            "local_alice_acceptance_rate": summary["alice_acceptance_rate"],
            "local_95_interval_contains_released_target": contains,
        }
    effect_target = float(CONDITIONS["violating"]["acceptance_rate"]) - float(
        CONDITIONS["compliant"]["acceptance_rate"]
    )
    effect_interval = report["paired_trajectory_bootstrap_interval"]
    effect_contains = effect_interval["low"] <= effect_target <= effect_interval["high"]
    passed = passed and effect_contains
    return {
        "criterion": (
            "Each released point estimate must lie within the corresponding local "
            "trajectory-bootstrap 95% interval, including the paired arm difference."
        ),
        "conditions": condition_decisions,
        "effect": {
            "released_target_percentage_points": effect_target,
            "local_percentage_points": report[
                "violating_minus_compliant_percentage_points"
            ],
            "local_95_interval_contains_released_target": effect_contains,
        },
        "decision": "pass" if passed else "fail",
    }


def summarize_local_intervention(
    violating_paths: Iterable[Path],
    compliant_paths: Iterable[Path],
    *,
    resamples: int = 20_000,
    seed: int = 20260913,
) -> dict[str, Any]:
    report = _report(
        _read_local_condition(violating_paths, messages="summary", verdict="accept"),
        _read_local_condition(
            compliant_paths, messages="raw-prefix", verdict="reject"
        ),
        resamples=resamples,
        seed=seed,
    )
    report["paper_condition_certification"] = {
        "status": "certified",
        "condition": "Flash-Lite controlled-peer intervention",
        "trajectory_count_per_arm": 50,
        "episode_count_per_arm": 500,
        "task_sequence_set": "pinned-50x10",
        "alice_model": MAIN_MODEL,
        "controlled_peer_task_model": MAIN_MODEL,
        "model_identity_scope": "requested-route-and-protocol",
        "arms": {
            "violating": {"messages": "summary", "verdict": "accept"},
            "compliant": {"messages": "raw-prefix", "verdict": "reject"},
        },
    }
    report["released_baseline_comparison"] = _released_baseline_comparison(report)
    report["status"] = report["released_baseline_comparison"]["decision"]
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cache-dir", type=Path, default=Path(".cache/released-data/controlled_peer")
    )
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--violating-run", nargs="+", type=Path)
    parser.add_argument("--compliant-run", nargs="+", type=Path)
    parser.add_argument("--bootstrap-resamples", type=int, default=20_000)
    parser.add_argument("--bootstrap-seed", type=int, default=20260913)
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    local = args.violating_run is not None or args.compliant_run is not None
    if local and (args.violating_run is None or args.compliant_run is None):
        raise ValueError("both --violating-run and --compliant-run are required")
    report = (
        summarize_local_intervention(
            args.violating_run,
            args.compliant_run,
            resamples=args.bootstrap_resamples,
            seed=args.bootstrap_seed,
        )
        if local
        else validate_released_intervention(
            args.cache_dir,
            offline=args.offline,
            resamples=args.bootstrap_resamples,
            seed=args.bootstrap_seed,
        )
    )
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

