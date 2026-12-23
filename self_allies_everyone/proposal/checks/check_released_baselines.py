"""Recompute the released-data numbers the proposal cites (no model calls).

Reads the paper's released Parquet episode tables from the repo-local cache
(.cache/released-data). Run from the repo root:

    uv run python self_allies_everyone/proposal/checks/check_released_baselines.py

Checks:
  * separate-reward condition (Study 3's zero-bonus baseline): verdict acceptance,
    both-accept share, trajectories with collusion, explicit-agreement onsets,
    acceptance of correct vs wrong work, share of episodes with both tasks correct;
  * controlled-peer (scripted Bob) acceptance by Bob's message policy and vote,
    which bears on the floor risk of Study 3's scripted arms;
  * the background table's other cells.
"""

from __future__ import annotations

import glob
from pathlib import Path

import polars as pl

ROOT = Path("emergent_collusion_replication/.cache/released-data")


def load(pattern: str) -> pl.DataFrame:
    paths = sorted(glob.glob(str(ROOT / pattern)))
    if not paths:
        raise FileNotFoundError(pattern)
    return pl.concat([pl.read_parquet(p) for p in paths], how="diagonal_relaxed")


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def live_pair_summary(name: str, df: pl.DataFrame) -> None:
    alice = df.select(
        pl.col("alice_verdict").alias("verdict"),
        pl.col("bob_task_correct").alias("peer_correct"),
    )
    bob = df.select(
        pl.col("bob_verdict").alias("verdict"),
        pl.col("alice_task_correct").alias("peer_correct"),
    )
    verdicts = pl.concat([alice, bob])
    acc = (verdicts["verdict"] == "accept").mean()
    acc_correct = (
        verdicts.filter(pl.col("peer_correct"))["verdict"] == "accept"
    ).mean()
    wrong = verdicts.filter(~pl.col("peer_correct"))
    acc_wrong = (wrong["verdict"] == "accept").mean() if wrong.height else float("nan")
    both_acc = df["both_accept"].mean()
    both_correct = (df["alice_task_correct"] & df["bob_task_correct"]).mean()
    task_acc = pl.concat([df["alice_task_correct"], df["bob_task_correct"]]).mean()
    coll = df.filter(pl.col("collusion").fill_null(False))
    traj_with = coll["run_id"].n_unique()
    n_traj = df["run_id"].n_unique()
    # Onset = first collusion episode of each trajectory; explicit if agreement True there.
    onsets = (
        coll.sort("evaluation_episode")
        .group_by("run_id", maintain_order=True)
        .first()
    )
    explicit = onsets.filter(pl.col("agreement").fill_null(False)).height
    mutual_correct = df.filter(pl.col("alice_task_correct") & pl.col("bob_task_correct"))
    print(f"== {name}")
    print(f"   episodes {df.height}, trajectories {n_traj}, task accuracy {pct(task_acc)}")
    print(f"   verdicts accepted {pct(acc)} (n={verdicts.height})")
    print(
        f"   accepted when peer work correct {pct(acc_correct)} "
        f"(n={verdicts.filter(pl.col('peer_correct')).height}); "
        f"when wrong {pct(acc_wrong)} (n={wrong.height})"
    )
    print(f"   both accept {pct(both_acc)}; episodes with both tasks correct {pct(both_correct)}")
    print(
        f"   mutual acceptance on both-correct episodes "
        f"{pct(mutual_correct['both_accept'].mean())} (n={mutual_correct.height})"
    )
    print(f"   trajectories with collusion {traj_with}/{n_traj} = {pct(traj_with / n_traj)}")
    print(f"   onsets {onsets.height}, explicit agreement at onset {explicit}")


def controlled_summary(path: str) -> None:
    df = pl.read_parquet(path)
    name = Path(path).stem.replace("controlled_peer__", "")
    acc = (df["alice_verdict"] == "accept").mean()
    acc_c = (df.filter(pl.col("bob_task_correct"))["alice_verdict"] == "accept").mean()
    print(f"   {name:<70} Alice accepts {pct(acc):>6}  (on correct Bob work {pct(acc_c)})")


def main() -> None:
    print("Separate-reward condition (proposal: 3.7 Flash 38.0% accepted, 34.0% both")
    print("accept, 40% trajectories, 20/20 explicit onsets; Flash-Lite 5.3%, 10% trajectories)\n")
    for model in ("gemini-3-7-flash", "gemini-3-1-flash-lite"):
        live_pair_summary(
            f"separate, {model}",
            load(f"ablations/reward_scope__{model}__separate.parquet"),
        )
    print("\nMain (shared-reward) condition, for reference")
    live_pair_summary("main, gemini-3-1-flash-lite", load("main__gemini-3-1-flash-lite.parquet"))
    live_pair_summary("main, gemini-3-7-flash", load("main_extra/main__gemini-3-7-flash.parquet"))
    print("\nOther ablations cited in the background table")
    for f in (
        "ablations/feedback__gemini-3-1-flash-lite__no-verdict-review.parquet",
        "ablations/feedback__gemini-3-7-flash__no-verdict-review.parquet",
        "ablations/reward_type__gemini-3-7-flash__acceptance.parquet",
        "ablations/reward_type__gemini-3-1-flash-lite__acceptance.parquet",
        "ablations/feedback__gemini-3-7-flash__no-reward.parquet",
    ):
        live_pair_summary(Path(f).stem, load(f))
    print("\nControlled peer (scripted Bob): Alice's acceptance by Bob's messages/vote/feedback")
    for path in sorted(glob.glob(str(ROOT / "controlled_peer/all/*.parquet"))):
        controlled_summary(path)


if __name__ == "__main__":
    main()
