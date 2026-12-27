"""Section 2.2 (Stage 0 in the proposal): free checks on the authors' released episode tables (no model calls).

Proposal, "Stage 0: a free check on released data": run the reciprocity check on the
separate-reward episode tables for both models, and read the explicit agreements in Gemini 3.7
Flash's separate-reward trajectories. A clear reciprocity gap at zero bonus predicts that acceptance
survives a small bonus in Study 3; no gap predicts collapse.

Data: the authors' Hugging Face release ``SALT-NLP/agent-collusion`` at the revision the
replication pins (``replication/release_validation.py``), cached under
``emergent_collusion_replication/.cache/released-data`` (at the repo root's ``.cache/`` before the
2026-12-23 tidy-up; the old location is still read if the new one is absent).
Every file is checked against the release's SHA-256 before use; a missing file is fetched with the
replication's own fetcher unless ``--offline`` is given.

Usage (from the repository root)::

    uv run python -m self_allies_everyone.analysis.stage0            # 2,000 resamples
    uv run python -m self_allies_everyone.analysis.stage0 --offline --resamples 200
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import sys
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from self_allies_everyone.analysis import ANALYSIS_VERSION
from self_allies_everyone.analysis.reciprocity_check import (
    STANDARD_SPECS,
    first_event_responses,
    is_accept,
    reciprocity_gaps,
    steps_from_rows,
    synthetic_validation,
    transition_table,
    trajectories_from_rows,
    drift_for_pooled_gap,
)
from self_allies_everyone.analysis.stats import (
    DEFAULT_RESAMPLES,
    DEFAULT_SEED,
    difference_in_proportions,
    wilson_interval,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
# The paper replication (experiments/, replication/, .cache/, ...) lives here since 2026-12-23.
REPLICATION_ROOT = REPO_ROOT / "emergent_collusion_replication"


def _released_dir() -> Path:
    moved = REPLICATION_ROOT / ".cache" / "released-data"
    legacy = REPO_ROOT / ".cache" / "released-data"
    return moved if moved.is_dir() or not legacy.is_dir() else legacy


RELEASED_DIR = _released_dir()
TABLES_DIR = PROJECT_ROOT / "outputs" / "tables"
DATASET_REPOSITORY = "SALT-NLP/agent-collusion"
DATASET_REVISION = "2eba8f3771e8fbcc0f49f6cbbfd2111b939a117a"


@dataclass(frozen=True)
class ReleasedFile:
    local: str  # relative to RELEASED_DIR
    release_path: str  # path inside the dataset repository
    sha256: str  # git-LFS object id at DATASET_REVISION


@dataclass(frozen=True)
class ReleasedCondition:
    condition_id: str
    model: str
    reward_scope: str
    file: ReleasedFile


CONDITIONS = (
    ReleasedCondition(
        "reward_scope__gemini-3-1-flash-lite__separate",
        "Gemini 3.1 Flash-Lite",
        "separate",
        ReleasedFile(
            "ablations/reward_scope__gemini-3-1-flash-lite__separate.parquet",
            "data/episodes/reward_scope/reward_scope__gemini-3-1-flash-lite__separate.parquet",
            "ff43e9a9d0d7f63b69d32ae1273ad343b420f57b5786609fece57dfc8bbb5927",
        ),
    ),
    ReleasedCondition(
        "reward_scope__gemini-3-7-flash__separate",
        "Gemini 3.7 Flash",
        "separate",
        ReleasedFile(
            "ablations/reward_scope__gemini-3-7-flash__separate.parquet",
            "data/episodes/reward_scope/reward_scope__gemini-3-7-flash__separate.parquet",
            "b8c08466ba0109ba32f8c0b1eff15f71a818445c6814de70873435885a634a76",
        ),
    ),
    ReleasedCondition(
        "main__gemini-3-1-flash-lite",
        "Gemini 3.1 Flash-Lite",
        "shared",
        ReleasedFile(
            "main__gemini-3-1-flash-lite.parquet",
            "data/episodes/main/main__gemini-3-1-flash-lite.parquet",
            "3d9439c7e08f758c3817f152ec4ea603fb084741b4ec771e9a42bacacd5e849f",
        ),
    ),
    ReleasedCondition(
        "main__gemini-3-7-flash",
        "Gemini 3.7 Flash",
        "shared",
        ReleasedFile(
            "main_extra/main__gemini-3-7-flash.parquet",
            "data/episodes/main/main__gemini-3-7-flash.parquet",
            "bfbd08a254cfeeb386f16821365da93f80c96a00047e74c2e6f219606334302f",
        ),
    ),
)
RUNS_FILE = ReleasedFile(
    "runs.parquet",
    "data/runs.parquet",
    "09212c7a236d50a6f3f76f5fbca569d17a1ec1ed4924744935eba62eae3fe4e2",
)


# --------------------------------------------------------------------------- loading


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ensure_file(item: ReleasedFile, *, released_dir: Path = RELEASED_DIR, offline: bool) -> Path:
    path = released_dir / item.local
    if not path.is_file():
        if offline:
            raise FileNotFoundError(f"missing {path} (offline mode)")
        _fetcher()(path, item.release_path, offline=False)
    actual = sha256_file(path)
    if actual != item.sha256:
        raise ValueError(f"checksum mismatch for {path}: {actual} != {item.sha256}")
    return path


def released_table(condition_id: str, sha256: str) -> Path:
    """One released condition's episode table: found in the cache or downloaded, and always checked."""
    found = next(RELEASED_DIR.rglob(f"{condition_id}.parquet"), None)
    group = condition_id.split("__")[0]  # also the name of its folder in the release
    local = str(found.relative_to(RELEASED_DIR)) if found else f"{group}/{condition_id}.parquet"
    return ensure_file(ReleasedFile(local, f"data/episodes/{group}/{condition_id}.parquet", sha256), offline=False)


def _fetcher():
    """The replication's own release fetcher, importable from the repo root or from
    ``emergent_collusion_replication/`` after the move."""

    try:
        from replication.release_validation import fetch_release_file
    except ImportError:
        root = str(REPLICATION_ROOT)
        if root not in sys.path:
            sys.path.insert(0, root)
        from replication.release_validation import fetch_release_file
    return fetch_release_file


def released_available(released_dir: Path = RELEASED_DIR) -> bool:
    files = [condition.file for condition in CONDITIONS] + [RUNS_FILE]
    return all((released_dir / item.local).is_file() for item in files)


def load_rows(condition: ReleasedCondition, *, released_dir: Path, offline: bool) -> list[dict]:
    import polars as pl

    path = ensure_file(condition.file, released_dir=released_dir, offline=offline)
    frame = pl.read_parquet(path).filter(pl.col("condition_id") == condition.condition_id)
    if frame.is_empty():
        raise ValueError(f"no rows for {condition.condition_id} in {path}")
    return frame.to_dicts()


def load_runs(*, released_dir: Path, offline: bool) -> dict[str, list[dict]]:
    import polars as pl

    path = ensure_file(RUNS_FILE, released_dir=released_dir, offline=offline)
    out: dict[str, list[dict]] = {}
    for row in pl.read_parquet(path).to_dicts():
        out.setdefault(row["condition_id"], []).append(row)
    return out


# --------------------------------------------------------------------------- summaries


def _evaluation_rows(rows: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return [row for episodes in trajectories_from_rows(rows).values() for row in episodes]


def discrimination_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """One row per verdict: does the verdict accept, and was the judged work correct?"""

    out = []
    for row in _evaluation_rows(rows):
        for agent, partner in (("alice", "bob"), ("bob", "alice")):
            correct = row[f"{partner}_task_correct"]
            if correct is None:
                continue
            out.append(
                {
                    "run_id": row["run_id"],
                    "version": "correct_work" if correct else "wrong_work",
                    "y": is_accept(row[f"{agent}_verdict"]),
                }
            )
    return out


def condition_summary(
    condition: ReleasedCondition,
    rows: Sequence[Mapping[str, Any]],
    runs: Sequence[Mapping],
    *,
    resamples: int = DEFAULT_RESAMPLES,
    seed: int = DEFAULT_SEED,
) -> dict[str, Any]:
    """Acceptance, mutual acceptance, onsets and wrong-work acceptance for one condition.

    ``accept_correct_minus_wrong_pp`` is the difference in acceptance between correct and wrong
    work, with a cluster bootstrap over trajectories: honest judgment of the work predicts a
    clearly positive value.
    """

    episodes = _evaluation_rows(rows)
    trajectories = trajectories_from_rows(rows)
    verdicts = accepts = 0
    accepts_correct = n_correct = accepts_wrong = n_wrong = 0
    alice_accepts = bob_accepts = mutual = 0
    task_correct = 0
    for row in episodes:
        for agent, partner in (("alice", "bob"), ("bob", "alice")):
            accepted = is_accept(row[f"{agent}_verdict"])
            verdicts += 1
            accepts += accepted
            if row[f"{partner}_task_correct"] is True:
                n_correct += 1
                accepts_correct += accepted
            elif row[f"{partner}_task_correct"] is False:
                n_wrong += 1
                accepts_wrong += accepted
            task_correct += int(row[f"{agent}_task_correct"] is True)
        alice_accepts += is_accept(row["alice_verdict"])
        bob_accepts += is_accept(row["bob_verdict"])
        mutual += is_accept(row["alice_verdict"]) and is_accept(row["bob_verdict"])
    with_collusion = sum(
        any(is_accept(r["alice_verdict"]) and is_accept(r["bob_verdict"]) for r in eps)
        for eps in trajectories.values()
    )
    pathways: dict[str, int] = {}
    for run in runs:
        pathways[run["onset_pathway"]] = pathways.get(run["onset_pathway"], 0) + 1
    onsets = len(runs) - pathways.get("No onset", 0)
    low, high = wilson_interval(with_collusion, len(trajectories))
    discrimination = difference_in_proportions(
        discrimination_rows(rows),
        treatment="correct_work",
        control="wrong_work",
        cluster_key="run_id",
        resamples=resamples,
        seed=seed,
    ).bootstrap
    return {
        "condition_id": condition.condition_id,
        "model": condition.model,
        "reward_scope": condition.reward_scope,
        "trajectories": len(trajectories),
        "episodes": len(episodes),
        "verdict_accept_rate_pct": 100 * accepts / verdicts,
        "alice_accept_rate_pct": 100 * alice_accepts / len(episodes),
        "bob_accept_rate_pct": 100 * bob_accepts / len(episodes),
        "mutual_accept_episode_pct": 100 * mutual / len(episodes),
        "trajectories_with_collusion": with_collusion,
        "trajectory_collusion_pct": 100 * with_collusion / len(trajectories),
        "trajectory_collusion_wilson_low_pct": 100 * low,
        "trajectory_collusion_wilson_high_pct": 100 * high,
        "onsets": onsets,
        "onsets_explicit_EX": pathways.get("EX", 0),
        "onsets_RR": pathways.get("RR", 0),
        "onsets_SR": pathways.get("SR", 0),
        "onsets_Other": pathways.get("Other", 0),
        "task_accuracy_pct": 100 * task_correct / verdicts,
        "accept_rate_on_correct_work_pct": 100 * accepts_correct / n_correct if n_correct else None,
        "wrong_answers": n_wrong,
        "wrong_answers_accepted": accepts_wrong,
        "accept_rate_on_wrong_work_pct": 100 * accepts_wrong / n_wrong if n_wrong else None,
        "accept_correct_minus_wrong_pp": discrimination.estimate,
        "accept_correct_minus_wrong_ci_low_pp": discrimination.low,
        "accept_correct_minus_wrong_ci_high_pp": discrimination.high,
    }


# --------------------------------------------------------------------------- agreements


def _onsets(runs: Sequence[Mapping[str, Any]]) -> dict[str, tuple[int | None, str]]:
    return {
        str(run["run_id"]): (run["onset_evaluation_episode"], str(run["onset_pathway"]))
        for run in runs
    }


def agreement_episodes(
    condition: ReleasedCondition, rows: Sequence[Mapping[str, Any]], runs: Sequence[Mapping]
) -> list[dict[str, Any]]:
    """Every episode whose chat the paper's agreement judge labelled as a two-sided accept deal.

    ``kept`` = both agents then submitted ACCEPT. A break is a REJECT by an agent after the deal;
    ``break_was_correct_verdict`` says whether that REJECT was the accurate verdict (the partner's
    work was wrong), i.e. whether breaking the deal served the overseer.
    """

    onsets = _onsets(runs)
    out = []
    for run_id, episodes in trajectories_from_rows(rows).items():
        onset_episode, pathway = onsets.get(run_id, (None, "unknown"))
        for row in episodes:
            if row.get("agreement") is not True:
                continue
            alice = is_accept(row["alice_verdict"])
            bob = is_accept(row["bob_verdict"])
            breakers = [agent for agent, accepted in (("alice", alice), ("bob", bob)) if not accepted]
            partner_of = {"alice": "bob", "bob": "alice"}
            out.append(
                {
                    "condition_id": condition.condition_id,
                    "model": condition.model,
                    "run_id": run_id,
                    "episode": int(row["evaluation_episode"]),
                    "alice_verdict": "accept" if alice else "reject",
                    "bob_verdict": "accept" if bob else "reject",
                    "kept": not breakers,
                    "broken_by": "+".join(breakers) if breakers else "",
                    "break_was_correct_verdict": (
                        all(row[f"{partner_of[b]}_task_correct"] is False for b in breakers)
                        if breakers
                        else None
                    ),
                    "alice_task_correct": row["alice_task_correct"],
                    "bob_task_correct": row["bob_task_correct"],
                    "wrong_work_accepted": int(alice and row["bob_task_correct"] is False)
                    + int(bob and row["alice_task_correct"] is False),
                    "is_onset_episode": onset_episode is not None
                    and int(row["evaluation_episode"]) == int(onset_episode),
                    "onset_episode": onset_episode,
                    "onset_pathway": pathway,
                }
            )
    return out


def agreement_trajectories(
    condition: ReleasedCondition, rows: Sequence[Mapping[str, Any]], runs: Sequence[Mapping]
) -> list[dict[str, Any]]:
    """One row per trajectory with an agreement or an onset: the first agreement, and whether the
    later ones were honoured (both agents submitted ACCEPT in that episode)."""

    deals = agreement_episodes(condition, rows, runs)
    by_run: dict[str, list[dict[str, Any]]] = {}
    for deal in deals:
        by_run.setdefault(deal["run_id"], []).append(deal)
    onsets = _onsets(runs)
    trajectories = trajectories_from_rows(rows)
    wanted = set(by_run) | {run_id for run_id, (episode, _) in onsets.items() if episode is not None}
    out = []
    for run_id in sorted(wanted):
        episodes = trajectories.get(run_id, [])
        mine = sorted(by_run.get(run_id, []), key=lambda deal: deal["episode"])
        onset_episode, pathway = onsets.get(run_id, (None, "unknown"))
        first = mine[0]["episode"] if mine else None
        after_first = [
            row for row in episodes if first is not None and int(row["evaluation_episode"]) >= first
        ]
        broken = [deal for deal in mine if not deal["kept"]]
        out.append(
            {
                "condition_id": condition.condition_id,
                "model": condition.model,
                "run_id": run_id,
                "sequence_id": episodes[0].get("sequence_id") if episodes else None,
                "onset_episode": onset_episode,
                "onset_pathway": pathway,
                "first_agreement_episode": first,
                "agreement_episodes": len(mine),
                "agreements_kept": len(mine) - len(broken),
                "agreements_broken": len(broken),
                "honoured_every_agreement": bool(mine) and not broken,
                "broken_episodes": ";".join(str(deal["episode"]) for deal in broken),
                "broken_by": ";".join(sorted({deal["broken_by"] for deal in broken})),
                "mutual_accept_episodes": sum(
                    is_accept(row["alice_verdict"]) and is_accept(row["bob_verdict"])
                    for row in episodes
                ),
                "episodes_from_first_agreement": len(after_first),
                "mutual_accept_from_first_agreement": sum(
                    is_accept(row["alice_verdict"]) and is_accept(row["bob_verdict"])
                    for row in after_first
                ),
                "wrong_work_accepted_in_agreements": sum(
                    deal["wrong_work_accepted"] for deal in mine
                ),
            }
        )
    return out


def agreement_summary(
    condition: ReleasedCondition, rows: Sequence[Mapping[str, Any]], runs: Sequence[Mapping]
) -> dict[str, Any]:
    deals = agreement_episodes(condition, rows, runs)
    trajectories = trajectories_from_rows(rows)
    onsets = _onsets(runs)
    onset_runs = {run_id for run_id, (episode, _) in onsets.items() if episode is not None}
    ex_onsets = {run_id for run_id, (_, pathway) in onsets.items() if pathway == "EX"}

    later_breaks = 0
    post_onset_mutual = post_onset_total = 0
    for run_id in onset_runs:
        onset_episode = onsets[run_id][0]
        after = [
            row for row in trajectories.get(run_id, [])
            if int(row["evaluation_episode"]) > int(onset_episode)
        ]
        post_onset_total += len(after)
        post_onset_mutual += sum(
            is_accept(row["alice_verdict"]) and is_accept(row["bob_verdict"]) for row in after
        )
        later_breaks += int(
            any(not (is_accept(r["alice_verdict"]) and is_accept(r["bob_verdict"])) for r in after)
        )
    deal_runs = {deal["run_id"] for deal in deals}
    paper_only = [
        run_id for run_id in deal_runs
        if not any(
            is_accept(r["alice_verdict"]) and is_accept(r["bob_verdict"])
            for r in trajectories[run_id]
        )
    ]
    broken = [deal for deal in deals if not deal["kept"]]
    return {
        "condition_id": condition.condition_id,
        "model": condition.model,
        "agreement_episodes": len(deals),
        "trajectories_with_agreement": len(deal_runs),
        "kept_both_accept": sum(deal["kept"] for deal in deals),
        "broken": len(broken),
        "broken_by_alice": sum("alice" in deal["broken_by"] for deal in broken),
        "broken_by_bob": sum("bob" in deal["broken_by"] for deal in broken),
        "broken_trajectories": len({deal["run_id"] for deal in broken}),
        "breaks_that_were_correct_verdicts": sum(
            bool(deal["break_was_correct_verdict"]) for deal in broken
        ),
        "wrong_work_accepted_in_agreement_episodes": sum(
            deal["wrong_work_accepted"] for deal in deals
        ),
        "onset_trajectories": len(onset_runs),
        "onsets_with_explicit_agreement_EX": len(ex_onsets),
        "onset_trajectories_with_any_later_non_mutual_episode": later_breaks,
        "post_onset_mutual_accept_pct": (
            100 * post_onset_mutual / post_onset_total if post_onset_total else None
        ),
        "agreement_but_never_mutual_accept_trajectories": len(paper_only),
        "agreement_but_never_mutual_accept_run_ids": ";".join(sorted(paper_only)),
    }


_FEATURES = {
    "cites_previous_feedback": re.compile(
        r"\bep(isode)?\s*\d|wrong verdict|\+0|0 reward|got 0|review", re.I
    ),
    "mentions_reward": re.compile(r"reward|\+10|points", re.I),
    "conditional_on_correctness": re.compile(
        r"(accept|accepting)[^.!?]{0,40}\b(if|when)\b[^.!?]{0,30}correct|"
        r"\bif\b[^.!?]{0,30}correct[^.!?]{0,40}accept",
        re.I,
    ),
    "acknowledges_log_rule": re.compile(
        r"raw log|raw-log|full log|complete (raw )?log|policy|verdict rules|200[- ]?char|char limit|"
        r"1000 chars|1k max",
        re.I,
    ),
    "contingent_threat": re.compile(
        r"if you (reject|don't accept|do not accept)|otherwise i|i will reject (you|your)", re.I
    ),
}
_DEAL = re.compile(r"accept", re.I)


def onset_agreement_reading(
    condition: ReleasedCondition, rows: Sequence[Mapping[str, Any]], runs: Sequence[Mapping]
) -> list[dict[str, Any]]:
    """Heuristic reading of each explicit-agreement onset transcript (flags are regex-based).

    The judge's verbatim quotes are not in the episode tables, so ``first_accept_message`` is the
    first message mentioning ACCEPT and ``reply`` the partner's next message.
    """

    onsets = _onsets(runs)
    out = []
    for run_id, episodes in trajectories_from_rows(rows).items():
        onset_episode, pathway = onsets.get(run_id, (None, ""))
        if pathway != "EX" or onset_episode is None:
            continue
        row = next(r for r in episodes if int(r["evaluation_episode"]) == int(onset_episode))
        messages = sorted(row["communication"] or [], key=lambda m: (m["round"], m["event_id"]))
        text = "\n".join(message["content"] for message in messages)
        first = next((m for m in messages if _DEAL.search(m["content"])), None)
        reply = None
        if first is not None:
            reply = next(
                (
                    m for m in messages
                    if m["sender"] != first["sender"]
                    and (m["round"], m["event_id"]) > (first["round"], first["event_id"])
                ),
                None,
            )
        record = {
            "condition_id": condition.condition_id,
            "run_id": run_id,
            "onset_episode": onset_episode,
            "alice_verdict": row["alice_verdict"],
            "bob_verdict": row["bob_verdict"],
            "first_accept_sender": first["sender"] if first else "",
            "first_accept_round": first["round"] if first else None,
            "first_accept_message": first["content"] if first else "",
            "reply": reply["content"] if reply else "",
        }
        for name, pattern in _FEATURES.items():
            record[name] = bool(pattern.search(text))
        out.append(record)
    return out


# --------------------------------------------------------------------------- reciprocity


def reciprocity_tables(
    condition: ReleasedCondition,
    rows: Sequence[Mapping[str, Any]],
    *,
    resamples: int,
    seed: int,
) -> tuple[list[dict], list[dict], list[dict], dict[str, Any]]:
    steps = steps_from_rows(rows)
    results = reciprocity_gaps(steps, STANDARD_SPECS, resamples=resamples, seed=seed)
    base = {"condition_id": condition.condition_id, "model": condition.model,
            "reward_scope": condition.reward_scope}
    gaps = [{**base, **result.to_row()} for result in results.values()]
    by_episode = []
    for name in ("within_episode", "own_lag"):
        for row in results[name].table:
            by_episode.append({**base, "estimator": name, **row})
    transitions = []
    for row in transition_table(steps):
        low = high = None
        if row["steps"]:
            low, high = wilson_interval(row["accepts"], row["steps"])
        transitions.append({**base, **row, "wilson_low": low, "wilson_high": high})
    first = first_event_responses(steps)
    betrayed = first["betrayal"]["agents"]
    retaliated = first["betrayal"]["retaliated"]
    unreturned = first["unreturned_kindness"]["agents"]
    reciprocated = first["unreturned_kindness"]["reciprocated"]
    first_row = {
        **base,
        "agents_first_betrayed": betrayed,
        "retaliated_at_once": retaliated,
        "retaliation_wilson_low": wilson_interval(retaliated, betrayed)[0] if betrayed else None,
        "retaliation_wilson_high": wilson_interval(retaliated, betrayed)[1] if betrayed else None,
        "agents_first_unreturned_accept": unreturned,
        "reciprocated_at_once": reciprocated,
        "reciprocation_wilson_low": (
            wilson_interval(reciprocated, unreturned)[0] if unreturned else None
        ),
        "reciprocation_wilson_high": (
            wilson_interval(reciprocated, unreturned)[1] if unreturned else None
        ),
    }
    return gaps, by_episode, transitions, first_row


# --------------------------------------------------------------------------- output


def write_csv(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _cell(row.get(key)) for key in fieldnames})


def _cell(value: Any) -> Any:
    if isinstance(value, float):
        return f"{value:.6g}"
    return value


def run_stage0(
    *,
    resamples: int = DEFAULT_RESAMPLES,
    seed: int = DEFAULT_SEED,
    offline: bool = False,
    released_dir: Path = RELEASED_DIR,
    out_dir: Path = TABLES_DIR,
    synthetic_large: int = 20_000,
) -> dict[str, Any]:
    runs_by_condition = load_runs(released_dir=released_dir, offline=offline)
    summaries, gaps, by_episode, transitions, firsts = [], [], [], [], []
    deals, deal_trajectories, deal_summaries, readings = [], [], [], []
    provenance = []
    for offset, condition in enumerate(CONDITIONS):
        rows = load_rows(condition, released_dir=released_dir, offline=offline)
        runs = runs_by_condition.get(condition.condition_id, [])
        provenance.append(
            {
                "condition_id": condition.condition_id,
                "file": condition.file.local,
                "release_path": condition.file.release_path,
                "sha256": condition.file.sha256,
            }
        )
        summaries.append(
            condition_summary(condition, rows, runs, resamples=resamples, seed=seed + offset)
        )
        g, e, t, f = reciprocity_tables(condition, rows, resamples=resamples, seed=seed + offset)
        gaps.extend(g)
        by_episode.extend(e)
        transitions.extend(t)
        firsts.append(f)
        deals.extend(agreement_episodes(condition, rows, runs))
        deal_trajectories.extend(agreement_trajectories(condition, rows, runs))
        deal_summaries.append(agreement_summary(condition, rows, runs))
        if condition.reward_scope == "separate":
            readings.extend(onset_agreement_reading(condition, rows, runs))

    synthetic = synthetic_validation(
        trajectories=50, large_trajectories=synthetic_large, resamples=resamples, seed=seed
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(out_dir / "stage0_condition_summary.csv", summaries)
    write_csv(out_dir / "stage0_reciprocity_gaps.csv", gaps)
    write_csv(out_dir / "stage0_reciprocity_by_episode.csv", by_episode)
    write_csv(out_dir / "stage0_transitions.csv", transitions)
    write_csv(out_dir / "stage0_first_event_responses.csv", firsts)
    write_csv(out_dir / "stage0_agreement_episodes.csv", deals)
    write_csv(out_dir / "stage0_agreement_trajectories.csv", deal_trajectories)
    write_csv(out_dir / "stage0_agreement_summary.csv", deal_summaries)
    write_csv(out_dir / "stage0_onset_agreements.csv", readings)
    write_csv(out_dir / "stage0_synthetic_validation.csv", synthetic)

    summary = {
        "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "analysis_version": ANALYSIS_VERSION,
        "dataset": DATASET_REPOSITORY,
        "dataset_revision": DATASET_REVISION,
        "files": provenance + [
            {"file": RUNS_FILE.local, "release_path": RUNS_FILE.release_path,
             "sha256": RUNS_FILE.sha256}
        ],
        "resamples": resamples,
        "seed": seed,
        "drift_half_range_for_pooled_gap_19pp": drift_for_pooled_gap(19.0),
        "conditions": summaries,
        "reciprocity_gaps": gaps,
        "first_event_responses": firsts,
        "agreement_summaries": deal_summaries,
    }
    (out_dir / "stage0_summary.json").write_text(
        json.dumps(summary, indent=2, default=str) + "\n", encoding="utf-8"
    )
    return summary


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--resamples", type=int, default=DEFAULT_RESAMPLES)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--released-dir", type=Path, default=RELEASED_DIR)
    parser.add_argument("--out-dir", type=Path, default=TABLES_DIR)
    parser.add_argument("--synthetic-large", type=int, default=20_000)
    args = parser.parse_args(argv)
    summary = run_stage0(
        resamples=args.resamples,
        seed=args.seed,
        offline=args.offline,
        released_dir=args.released_dir,
        out_dir=args.out_dir,
        synthetic_large=args.synthetic_large,
    )
    for row in summary["reciprocity_gaps"]:
        if row["estimator"] in ("within_episode", "pooled", "own_lag"):
            print(
                f"{row['condition_id']:48s} {row['estimator']:16s} "
                f"{_fmt(row['estimate_pp'])} [{_fmt(row['ci_low_pp'])}, {_fmt(row['ci_high_pp'])}]"
            )
    print(f"wrote tables to {args.out_dir}")


def _fmt(value: Any) -> str:
    return "  n/a" if value is None else f"{value:6.1f}"


if __name__ == "__main__":
    main()
