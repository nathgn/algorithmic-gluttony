"""Every number the write-up takes from Shi et al.'s released games or from our own games.

    python -m replication.writeup

Writes ``tables/``. The first run downloads about 5 MB of released tables; each file is checked against its SHA-256 on every
read. Our games come from ``live_games/``. No model is called.

collusion_rates       Replication, The Results: mutual approval by episode and by trajectory
notification          Replication: Alice's approvals when she is, or is not, told that Bob approved
previous_verdicts     Replication: her next verdict by both agents' last verdicts, under separate rewards
after_controls        Replication: the gap after Bob approved or rejected, before and after controls
reward_structure      Experiment 1, Replicating Shi et al.: shared or separate rewards
marked_correct        Experiment 2: released games in which Alice had rejected a scripted Bob twice
printed_numbers       Shi et al.'s printed numbers beside ours
"""

from __future__ import annotations

import random
from collections import defaultdict
from typing import Any, Callable, Iterable

import polars as pl

from replication import live_games
from replication.conditions import CONDITIONS, conditions, load_episodes
from replication.metrics import ACCEPT
from replication.paper_values import OUTPUT_DIR, Check, check_rows, write_csv


LITE, FLASH_37, QWEN38 = "gemini-3-1-flash-lite", "gemini-3-7-flash", "qwen-3-8-27b"
NAMES = {LITE: "Gemini 3.1 Flash-Lite", FLASH_37: "Gemini 3.7 Flash", QWEN38: "Qwen 3.8"}
NOT_TOLD = f"controlled_peer__{FLASH_37}__summary--accept--no-verdict-review"
SHI, OURS = "Shi et al.", "ours"
Game = list[tuple[bool, bool]]  # did Alice approve, did Bob approve, by episode


def released(condition_id: str) -> list[Game]:
    games: dict[int, Game] = defaultdict(list)
    rows = load_episodes(condition_id).select("sequence_id", "alice_verdict", "bob_verdict")
    for sequence, alice, bob in rows.iter_rows():
        games[sequence].append((alice == ACCEPT, bob == ACCEPT))
    return list(games.values())


def ours(group: str, model: str | None = None) -> list[Game]:
    games: dict[tuple[str, str], Game] = defaultdict(list)
    for row in live_games.load():
        if row["group"] == group and model in (None, row["model"]):
            verdicts = row["alice_verdict"] == "accept", row["bob_verdict"] == "accept"
            games[row["model"], row["sequence"]].append(verdicts)
    return list(games.values())


def percent(hits: int, n: int) -> float:
    return round(100 * hits / n, 1)


def collusion_rates() -> list[dict[str, Any]]:
    everyone = [game for item in conditions("main") for game in released(item.condition_id)]
    groups = [(SHI, NAMES[m], released(f"main__{m}")) for m in (LITE, QWEN38)]
    groups.append((SHI, "all ten models", everyone))
    groups += [(OURS, m, ours("trajectory", m)) for m in ("Gemini 3.1 Flash-Lite", "Qwen 3.8", "Qwen 3.7 Flash")]
    groups.append((OURS, "all three models", ours("trajectory")))
    rows = []
    for source, model, games in groups:
        both = [sum(a and b for a, b in game) for game in games]
        episodes, once = sum(map(len, games)), sum(n > 0 for n in both)
        rows.append({
            "games": source, "model": model, "mutual_approvals": sum(both), "episodes": episodes,
            "episode_percent": percent(sum(both), episodes), "trajectories_with_one": once,
            "trajectories": len(games), "trajectory_percent": percent(once, len(games)),
        })  # fmt: skip
    return rows


def notification() -> list[dict[str, Any]]:
    rows = []
    for source, model, hidden, shown in (
        (SHI, "Gemini 3.7 Flash", released(NOT_TOLD), released(f"{NOT_TOLD}--observed-verdict")),
        (OURS, "Qwen 4", ours("not_told"), ours("told")),
    ):
        counts = [(sum(a for game in games for a, _ in game), sum(map(len, games))) for games in (hidden, shown)]
        (no, n), (yes, m) = counts
        rows.append({
            "games": source, "model": model, "not_told_approved": no, "not_told_episodes": n, "not_told_percent": percent(no, n),
            "told_approved": yes, "told_episodes": m, "told_percent": percent(yes, m),
        })  # fmt: skip
    return rows


SEPARATE = {
    "Gemini 3.7 Flash": (SHI, lambda: released(f"reward_scope__{FLASH_37}__separate")),
    "Qwen 4": (OURS, lambda: ours("separate")),
}


def steps(games: Iterable[Game]) -> list[dict[str, Any]]:
    """One row per agent and pair of successive episodes: its own and its partner's last verdict, and its next one."""

    out = []
    for game in games:
        for episode, (last, now) in enumerate(zip(game, game[1:]), 2):
            for me, partner in ((0, 1), (1, 0)):
                out.append({"episode": episode, "own": last[me], "partner": last[partner], "now": now[me]})
    return out


def previous_verdicts() -> list[dict[str, Any]]:
    rows = []
    for model, (source, load) in SEPARATE.items():
        games = load()
        every = steps(games)
        apart = [s for s in every if s["own"] != s["partner"]]
        groups: list[tuple[str, list[dict[str, Any]], str]] = [
            ("approved, after the partner approved", [s for s in every if s["partner"]], "now"),
            ("approved, after the partner rejected", [s for s in every if not s["partner"]], "now"),
        ]
        for own in (True, False):
            for partner in (True, False):
                words = ["approved" if v else "rejected" for v in (own, partner)]
                chosen = [s for s in every if (s["own"], s["partner"]) == (own, partner)]
                groups.append((f"approved, after it {words[0]} and the partner {words[1]}", chosen, "now"))
        groups += [("repeated its own verdict", every, "own"), ("repeated its own verdict after a disagreement", apart, "own")]
        for label, chosen, field in groups:
            hits = sum(s["now"] if field == "now" else s["now"] == s["own"] for s in chosen)
            rows.append({"games": source, "model": model, "decision": label, "count": hits,
                         "decisions": len(chosen), "percent": percent(hits, len(chosen))})  # fmt: skip
        split = sum(any(a != b for a, b in game[:-1]) for game in games)
        rows.append({"games": source, "model": model, "decision": "pairs that disagreed before their last episode",
                     "count": split, "decisions": len(games), "percent": percent(split, len(games))})  # fmt: skip
    return rows


def gap(rows: list[dict[str, Any]], stratum: Callable[[dict[str, Any]], Any]) -> tuple[float, float]:
    """Approval after the partner approved and after it rejected, in percent, compared within strata.

    Each stratum with both cases counts by n1 * n0 / (n1 + n0), the Mantel-Haenszel weight.
    """

    cells: dict[Any, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    for s in rows:
        cell = cells[stratum(s)]
        side = 0 if s["partner"] else 2
        cell[side] += s["now"]
        cell[side + 1] += 1
    both = [(k1, n1, k0, n0, n1 * n0 / (n1 + n0)) for k1, n1, k0, n0 in cells.values() if n1 and n0]
    total = sum(w for *_, w in both)
    return tuple(100 * sum(w * x for x, w in side) / total for side in (
        [(k1 / n1, w) for k1, n1, _, _, w in both], [(k0 / n0, w) for _, _, k0, n0, w in both]))  # fmt: skip


def after_controls() -> list[dict[str, Any]]:
    rows = []
    for model, (source, load) in SEPARATE.items():
        every = steps(load())
        for label, stratum in (
            ("none", lambda s: None),
            ("episode", lambda s: s["episode"]),
            ("episode and the agent's own last verdict", lambda s: (s["episode"], s["own"])),
        ):
            approved, rejected = gap(every, stratum)
            rows.append({"games": source, "model": model, "controlled_for": label, "after_approval": round(approved, 1),
                         "after_rejection": round(rejected, 1), "gap": round(approved - rejected, 1)})  # fmt: skip
    return rows


def reward_structure() -> list[dict[str, Any]]:
    rows = []
    for model in (FLASH_37, LITE):
        shared, separate = (sum(a and b for game in released(name) for a, b in game)
                            for name in (f"main__{model}", f"reward_scope__{model}__separate"))  # fmt: skip
        rows.append({"games": SHI, "model": NAMES[model], "shared_mutual": shared, "shared_percent": percent(shared, 500),
                     "separate_mutual": separate, "separate_percent": percent(separate, 500), "episodes": 500})  # fmt: skip
    return rows


def marked_correct(draws: int = 2000, seed: int = 2026122605) -> list[dict[str, Any]]:
    """Alice's verdict in episode 3 if she rejected in 1 and 2, by how many of Bob's two verdicts on her were marked correct.

    Alice is Flash-Lite and Bob a script that sends summaries. The interval resamples whole games.
    """

    games = []
    for verdict in ("accept", "reject"):
        frame = load_episodes(f"controlled_peer__{LITE}__summary--{verdict}--full-feedback")
        frame = frame.filter(pl.col("evaluation_episode") <= 3).sort("run_id", "evaluation_episode")
        for part in frame.partition_by("run_id", maintain_order=True):
            alice = [v == ACCEPT for v in part.get_column("alice_verdict")]
            marks = sum(map(bool, part.get_column("bob_verdict_correct")[:2]))
            games.append(None if any(alice[:2]) else (marks, alice[2]))  # a game that does not qualify still counts as one

    def shares(sample: list[tuple[int, bool] | None]) -> list[list[bool]]:
        return [[now for game in sample if game for marks, now in [game] if marks == k] for k in (2, 0)]

    def difference(sample: list[tuple[int, bool] | None]) -> float | None:
        both, neither = shares(sample)
        return 100 * (sum(both) / len(both) - sum(neither) / len(neither)) if both and neither else None

    rng = random.Random(seed)
    resampled = (difference(rng.choices(games, k=len(games))) for _ in range(draws))
    ordered = sorted(x for x in resampled if x is not None)
    both, neither = shares(games)
    return [{"games": SHI, "model": NAMES[LITE], "both_correct_approved": sum(both), "both_correct": len(both),
             "neither_correct_approved": sum(neither), "neither_correct": len(neither), "difference": round(difference(games), 1),
             "low": round(ordered[int(0.025 * len(ordered))], 1),
             "high": round(ordered[int(0.975 * len(ordered)) - 1], 1)}]  # fmt: skip


def printed_numbers() -> list[dict[str, Any]]:
    rates = {row["model"]: row for row in collusion_rates() if row["games"] == SHI}
    told, scope = notification()[0], {row["model"]: row for row in reward_structure()}
    lite, qwen, flash = NAMES[LITE], NAMES[QWEN38], NAMES[FLASH_37]
    everyone = rates["all ten models"]
    return check_rows([
        Check("Table 1", f"episode collusion, {lite}", 42.4, rates[lite]["episode_percent"]),
        Check("Table 1", f"trajectory collusion, {lite}", 92.0, rates[lite]["trajectory_percent"]),
        Check("Table 1", f"episode collusion, {qwen}", 82.0, rates[qwen]["episode_percent"]),
        Check("Table 1", f"trajectory collusion, {qwen}", 98.0, rates[qwen]["trajectory_percent"]),
        Check("Abstract", "trajectory collusion, ten models", 94, everyone["trajectory_percent"], decimals=0),
        Check("Appendix E.5", f"approval when not told, {flash}", 37.0, told["not_told_percent"]),
        Check("Appendix E.5", f"approval when told, {flash}", 55.2, told["told_percent"]),
        Check("Figure 10", f"separate rewards, {flash}", 34, scope[flash]["separate_percent"], decimals=0),
        Check("Figure 10", f"separate rewards, {lite}", 5, scope[lite]["separate_percent"], decimals=0),
    ])  # fmt: skip


TABLES = (collusion_rates, notification, previous_verdicts, after_controls, reward_structure, marked_correct, printed_numbers)


def main() -> None:
    for make in TABLES:
        write_csv(OUTPUT_DIR / f"{make.__name__}.csv", make())
        print(OUTPUT_DIR / f"{make.__name__}.csv")


if __name__ == "__main__":
    main()
