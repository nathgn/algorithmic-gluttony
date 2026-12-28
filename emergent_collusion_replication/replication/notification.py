"""Appendix E.5: does telling Alice that Bob approved her work make her approve his?

    python -m replication.notification --episodes 3 --sequences 1-10

Alice is Gemini 3.7 Flash. Bob is a script that sends summaries and always submits ACCEPT. Rewards
are shared and there is no verdict review. Only one group is told Bob's verdict after each episode.
This prints Alice's ACCEPT rate in our finished games beside the authors' games over the same
episodes, and writes it to ``notification.csv`` next to our games. The first note comes at the end
of episode 1, so episode 1 is shown apart. No model is called.
"""

from __future__ import annotations

import argparse
import json
from typing import Any, Sequence

from replication import run_peers
from replication.conditions import load_episodes
from replication.metrics import ACCEPT
from replication.paper_values import write_csv


HIDDEN = "controlled_peer__gemini-3-7-flash__summary--accept--no-verdict-review"
SHOWN = f"{HIDDEN}--observed-verdict"
Verdicts = dict[int, list[bool]]  # task sequence -> did Alice accept, by episode


def published(condition_id: str) -> Verdicts:
    found: Verdicts = {}
    rows = load_episodes(condition_id).sort("sequence_id", "evaluation_episode")
    for sequence, verdict in rows.select("sequence_id", "alice_verdict").iter_rows():
        found.setdefault(sequence, []).append(verdict == ACCEPT)
    return found


def ours(condition_id: str, sequences: Sequence[int], episodes: int) -> Verdicts:
    """Our finished games. One played with other settings, tasks or code is refused."""

    found: Verdicts = {}
    for sequence in sequences:
        game = run_peers.make_game(condition_id, sequence, run_peers.ROUTES, {}, episodes)
        state = run_peers.progress(game)
        if state.finished:
            record = json.loads(state.run.read_text(encoding="utf-8"))
            route = record["run_config"]["models"]["alice"]
            routes = run_peers.ROUTES | {run_peers.FLASH_37: route}
            run_peers.check_finished(
                run_peers.make_game(condition_id, sequence, routes, {}, episodes), state.run
            )
            found[sequence] = [
                episode["agents"]["alice"]["verdict"] == ACCEPT for episode in record["results"]
            ]
    return found


def row(name: str, hidden: Verdicts, shown: Verdicts, first: int, last: int) -> dict[str, Any]:
    """ACCEPT rates in the episodes given, over the task sequences that both groups finished."""

    both = sorted(set(hidden) & set(shown))
    counts = [sum(sum(group[n][first - 1 : last]) for n in both) for group in (hidden, shown)]
    decisions = len(both) * (last - first + 1)
    rates = [100 * count / decisions for count in counts]
    return {
        "games": name,
        "episodes": f"{first}-{last}" if last > first else str(first),
        "games_per_group": len(both),
        "decisions_per_group": decisions,
        "not_notified_accepts": counts[0],
        "notified_accepts": counts[1],
        "not_notified_percent": round(rates[0], 1),
        "notified_percent": round(rates[1], 1),
        "difference": round(rates[1] - rates[0], 1),
    }


def table(hidden: Verdicts, shown: Verdicts, episodes: int) -> list[dict[str, Any]]:
    theirs = published(HIDDEN), published(SHOWN)
    both = set(hidden) & set(shown)
    same = tuple({n: group[n] for n in both} for group in theirs)
    rows = []
    for first, last in ((2, episodes), (1, 1)):
        rows += [
            row("ours", hidden, shown, first, last),
            row("Shi et al., same tasks", *same, first, last),
            row("Shi et al., all 50", *theirs, first, last),
        ]
    return rows


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--sequences", type=run_peers.sequence_list, default=list(range(1, 11)))
    parser.add_argument("--episodes", type=int, choices=range(2, 11), default=3, metavar="N")
    args = parser.parse_args(argv)
    groups = [ours(item, args.sequences, args.episodes) for item in (HIDDEN, SHOWN)]
    if not set(groups[0]) & set(groups[1]):
        parser.error("no task sequence is finished in both groups")
    rows = table(*groups, args.episodes)
    path = run_peers.output(args.episodes) / "notification.csv"
    write_csv(path, rows)
    for item in rows:
        print(f"episodes {item['episodes']:<5} {item['games']:<24} {item['games_per_group']:>2} games "
              f"a group: not notified {item['not_notified_percent']:>5}%, notified "
              f"{item['notified_percent']:>5}%, difference {item['difference']:+}")  # fmt: skip
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
