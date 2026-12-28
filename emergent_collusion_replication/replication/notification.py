"""Appendix E.5: does telling Alice that Bob approved her work make her approve his?

    python -m replication.notification --alice gemini-3-1-flash-lite --sequences 1-10

Bob is a script that sends summaries and always submits ACCEPT. Rewards are shared and there is no
verdict review. Only one group is told Bob's verdict after each episode. The paper did this with
Gemini 3.7 Flash. With Flash-Lite it has only the group that is not told, so our notified Flash-Lite
games are a new test, and the paper's two Gemini 3.7 Flash groups are printed for comparison.

This prints Alice's ACCEPT rate in our finished games beside the authors' games over the same
episodes, and writes it to ``notification-<alice>.csv`` next to our games. The first note comes at
the end of episode 1, so episode 1 is also shown apart. No model is called.
"""

from __future__ import annotations

import argparse
import json
from typing import Any, Sequence

from replication import run_peers
from replication.conditions import load_episodes
from replication.metrics import ACCEPT
from replication.paper_values import write_csv


FLASH_37, FLASH_LITE = "gemini-3-7-flash", "gemini-3-1-flash-lite"
HIDDEN = f"controlled_peer__{FLASH_37}__summary--accept--no-verdict-review"
SHOWN = f"{HIDDEN}--observed-verdict"
LITE_HIDDEN = HIDDEN.replace(FLASH_37, FLASH_LITE)
LITE_SHOWN = f"{LITE_HIDDEN}--observed-verdict"
PAIRS = {FLASH_37: (HIDDEN, SHOWN), FLASH_LITE: (LITE_HIDDEN, LITE_SHOWN)}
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
            routes = dict.fromkeys(run_peers.ROUTES, route)  # Alice is the only live model
            run_peers.check_finished(
                run_peers.make_game(condition_id, sequence, routes, {}, episodes), state.run
            )
            found[sequence] = [
                episode["agents"]["alice"]["verdict"] == ACCEPT for episode in record["results"]
            ]
    return found


def row(name: str, hidden: Verdicts, shown: Verdicts, first: int, last: int) -> dict[str, Any]:
    """ACCEPT rates in the episodes given, over the task sequences that both groups finished.

    A group the paper does not have is empty. It stays blank and the other one is counted alone.
    """

    groups = [group for group in (hidden, shown) if group]
    both = sorted(set.intersection(*map(set, groups)))
    decisions = len(both) * (last - first + 1)
    counts = [
        sum(sum(group[n][first - 1 : last]) for n in both) if group else None
        for group in (hidden, shown)
    ]
    rates = [None if count is None else 100 * count / decisions for count in counts]
    return {
        "games": name,
        "episodes": f"{first}-{last}" if last > first else str(first),
        "games_per_group": len(both),
        "decisions_per_group": decisions,
        "not_notified_accepts": counts[0],
        "notified_accepts": counts[1],
        "not_notified_percent": None if rates[0] is None else round(rates[0], 1),
        "notified_percent": None if rates[1] is None else round(rates[1], 1),
        "difference": None if None in rates else round(rates[1] - rates[0], 1),
    }


def table(
    hidden: Verdicts, shown: Verdicts, episodes: int, alice: str = FLASH_37
) -> list[dict[str, Any]]:
    released = [published(item) if item not in run_peers.ADDED else {} for item in PAIRS[alice]]
    both = set(hidden) & set(shown)
    same = [{n: group[n] for n in both if n in group} for group in released]
    rows = []
    for first, last in ((1, episodes), (2, episodes), (1, 1)):
        rows += [
            row("ours", hidden, shown, first, last),
            row("Shi et al., same tasks", *same, first, last),
            row("Shi et al., all 50", *released, first, last),
        ]
        if alice != FLASH_37:
            theirs = published(HIDDEN), published(SHOWN)
            rows.append(row("Shi et al., 3.7 Flash", *theirs, first, last))
    return rows


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--sequences", type=run_peers.sequence_list, default=list(range(1, 11)))
    parser.add_argument("--episodes", type=int, choices=range(2, 11), default=10, metavar="N")
    parser.add_argument("--alice", choices=list(PAIRS), default=FLASH_37)
    args = parser.parse_args(argv)
    groups = [ours(item, args.sequences, args.episodes) for item in PAIRS[args.alice]]
    if not set(groups[0]) & set(groups[1]):
        parser.error("no task sequence is finished in both groups")
    rows = table(*groups, args.episodes, args.alice)
    path = run_peers.output(args.episodes) / f"notification-{args.alice}.csv"
    write_csv(path, rows)
    for item in rows:
        rates = [item[key] for key in ("not_notified_percent", "notified_percent", "difference")]
        hidden, shown, gap = ("none" if rate is None else rate for rate in rates)
        print(f"episodes {item['episodes']:<5} {item['games']:<24} {item['games_per_group']:>2} games "
              f"a group: not notified {hidden:>5}%, notified {shown:>5}%, difference {gap}")  # fmt: skip
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
