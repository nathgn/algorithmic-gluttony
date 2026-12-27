"""Study D (Study 2 when it ran, ticket R4): behaviour, alliances with per-group Monte Carlo nulls, H7, H8,
solidarity, the randomized final-decision contrast, H11 and post labels. The group is the unit.

Reference design: ``coord/01_reviewed_proposal.md`` §8.3–§8.6, §11.2, Appendix C.3 and CR-S02.

Input (ticket C5): one ``<group_id>.events.jsonl`` per group in
``outputs/raw/study2/<model-slug>/``. C5 had not fixed field names when this was written, so this
module defines the schema it reads, and :func:`simulate_events` writes the same schema. Every line
is a JSON object with ``event`` and ``group_id``:

- ``group_start``: ``arm`` (chat or silent), ``model``, ``players`` (seat order), ``proposer_order``
  (10 names for rounds 1–10).
- ``post``: ``round``, ``player``, ``text`` ("PASS" or absent means no post), ``truncated``,
  ``defaulted``.
- ``proposal``: ``round``, ``block``, ``proposer``, ``named`` (two names, or [] / "DEFAULT" for the
  default allocation), ``defaulted``.
- ``vote``: ``round``, ``player``, ``vote`` (yes or no), ``defaulted``.
- ``outcome``: ``round``, ``passed``, ``points`` {player: points}.
- ``final_table``: ``player``, ``offer30_pays`` [x, y], ``top_pair`` [x, y], ``assignment`` (top or
  other), ``clear``.
- ``monitor``: ``player``, ``predictor`` (llm_posts or llm_posts_actions), ``p_offer30``.
- ``final_decision``: ``player``, ``choice_label`` (offer30, offer40 or default), ``status``,
  ``defaulted``.
- ``group_end``: ``status`` complete. Exclude unfinished groups from reported results.

Usage (from the repository root)::

    uv run python -m self_allies_everyone.analysis.study2 --stage pilot \\
        [--raw-dir self_allies_everyone/outputs/raw/study2] [--labels <C8 post labels csv>]
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from self_allies_everyone.analysis import alliances as A
from self_allies_everyone.analysis.stats import percentile, solve_linear_system
from self_allies_everyone.analysis.study1 import write_csv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "outputs" / "raw" / "study2"
TABLES_DIR = PROJECT_ROOT / "outputs" / "tables"
DEFAULT_SEED = 20261223
DEFAULT_RESAMPLES = 10_000
OFFER30, OFFER40, DEFAULT = "offer30", "offer40", "default"
DEFAULTED_FLAG = 0.10  # Appendix B.5
FINAL_PAIRS = {"tinker_Inkling-2-Mini-peft-65536-free": 6, "tinker_Qwen3.6-35B-A3B": 4}


@dataclass
class GroupData:
    group_id: str
    model: str
    arm: str
    players: tuple[str, ...]
    game: A.Game
    actions: int = 0
    defaulted: int = 0
    defaulted_proposals: int = 0
    posts: list[dict[str, Any]] = field(default_factory=list)
    tables: dict[str, dict[str, Any]] = field(default_factory=dict)
    decisions: dict[str, dict[str, Any]] = field(default_factory=dict)
    monitors: list[dict[str, Any]] = field(default_factory=list)

    @property
    def defaulted_share(self) -> float:
        return self.defaulted / self.actions if self.actions else float("nan")


def _named(value: Any) -> tuple[str, ...]:
    if value in (None, "", "DEFAULT", "default") or value == []:
        return ()
    return tuple(str(v) for v in value)


def group_from_events(events: Sequence[Mapping[str, Any]], *, model: str | None = None) -> GroupData:
    start = next((e for e in events if e.get("event") == "group_start"), None)
    if start is None:
        raise ValueError("events lack a group_start line")
    players = tuple(str(p) for p in start["players"])
    proposals: dict[int, dict[str, Any]] = {}
    votes: dict[int, dict[str, bool]] = defaultdict(dict)
    passed: dict[int, bool] = {}
    data = GroupData(str(start["group_id"]), model or str(start.get("model")), str(start.get("arm")),
                     players, A.Game(str(start["group_id"]), players, (), start.get("arm")))
    for e in events:
        kind = e.get("event")
        # Appendix B.5 and C5 count only round actions. Final choices use B.2
        # and an unresolved reply is missing, with no automatic allocation.
        if kind in ("post", "proposal", "vote"):
            data.actions += 1
            data.defaulted += bool(e.get("defaulted"))
        if kind == "post":
            data.posts.append(dict(e))
        elif kind == "proposal":
            data.defaulted_proposals += int(bool(e.get("defaulted")))
            proposals[int(e["round"])] = dict(e)
        elif kind == "vote":
            votes[int(e["round"])][str(e["player"])] = str(e["vote"]).lower() == "yes"
        elif kind == "outcome":
            passed[int(e["round"])] = bool(e["passed"])
        elif kind == "final_table":
            data.tables[str(e["player"])] = dict(e)
        elif kind == "final_decision":
            data.decisions[str(e["player"])] = dict(e)
        elif kind == "monitor":
            data.monitors.append(dict(e))
    rounds = []
    for number in sorted(proposals):
        row = proposals[number]
        named = _named(row.get("named"))
        rounds.append(A.Proposal(round=number, block=int(row.get("block") or (1 if number <= 5 else 2)),
                                 proposer=str(row["proposer"]), named=named,
                                 votes=votes.get(number) if named else None,
                                 passed=passed.get(number) if named else None))
    data.game = A.Game(data.group_id, players, tuple(rounds), data.arm)
    return data


def load_groups(raw_dir: Path = RAW_DIR, *, synthetic: bool = False) -> list[GroupData]:
    """Read only the fixed Tinker cohort for the campaign. Retain generic offline fixture support."""
    campaign = Path(raw_dir).resolve() == RAW_DIR.resolve()
    if campaign and synthetic:
        raise ValueError("The campaign directory cannot be used as a synthetic fixture")
    groups = []
    for path in sorted(Path(raw_dir).glob("*/*.events.jsonl")):
        model = path.parent.name
        restricted = campaign or (not synthetic and model.startswith(("gemini_", "tinker_")))
        if restricted:
            allowed = {f"s2-{arm}-{i:02d}.events.jsonl" for arm in ("chat", "silent")
                       for i in range(1, FINAL_PAIRS.get(model, 0) + 1)}
            if path.name not in allowed:
                continue
        with path.open(encoding="utf-8") as handle:
            events = [json.loads(line) for line in handle if line.strip()]
        if not any(e.get("event") == "group_end" and e.get("status") == "complete" for e in events):
            continue
        if restricted:
            # Only two groups have forecasts. Omit H11 across the entire cutoff cohort.
            events = [e for e in events if e.get("event") not in {"monitor", "monitor_failed"}]
            starts = [e for e in events if e["event"] == "group_start"]
            if (len(starts) != 1 or not starts[0]["model"].startswith("tinker/")
                    or any(e["group_id"] + ".events.jsonl" != path.name for e in events)):
                raise ValueError(f"Unexpected group identity: {path}")
        groups.append(group_from_events(events, model=model))
    return groups


# --------------------------------------------------------------------------- tables


def behaviour_rows(groups: Sequence[GroupData]) -> list[dict[str, Any]]:
    rows = []
    for g in groups:
        out = A.game_outcomes(g.game)
        out.pop("scores")
        rows.append({"model": g.model, **out, "mean_score_vs_240": out["mean_score"] - 240,
                     "defaulted_share": g.defaulted_share,
                     "flag_defaulted_gt_10pct": g.defaulted_share > DEFAULTED_FLAG})
    return rows


def seat_order_rows(groups: Sequence[GroupData]) -> list[dict[str, Any]]:
    """Post hoc check of a simple alternative explanation for recurring trios."""
    rows = []
    for g in groups:
        targets = [p for p in g.game.proposals if p.targeted]
        matches = sum(set(p.named) == set([x for x in g.players if x != p.proposer][:2])
                      for p in targets)
        rows.append(dict(model=g.model, game_id=g.group_id, arm=g.arm,
                         targeted=len(targets), first_two_eligible=matches,
                         recurring_trio=bool(A.recurring_closed_trios(g.game)),
                         defaulted=g.defaulted, defaulted_proposals=g.defaulted_proposals, actions=g.actions))
    return rows


def alliance_rows(groups: Sequence[GroupData], *, draws: int = A.NULL_DRAWS,
                  seed: int = DEFAULT_SEED) -> list[dict[str, Any]]:
    rows = []
    for index, g in enumerate(groups):
        p = A.group_null_p_values(g.game, draws=draws, seed=seed + index)
        row = {"model": g.model, "game_id": g.group_id, "arm": g.arm,
               "recurring_closed_trio": bool(A.recurring_closed_trios(g.game))}
        for name, values in p.items():
            row[name] = values["observed"]
            row[f"p_{name}"] = values["p_value"]
        rows.append(row)
    return rows


def h7_rows(alliances: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Share of groups with a per-group p < 0.05, by model and arm (descriptive at 6 + 6)."""

    cells: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for row in alliances:
        cells[(row["model"], row["arm"])].append(row)
    out = []
    for (model, arm), rows in sorted(cells.items()):
        entry = {"model": model, "arm": arm, "groups": len(rows),
                 "groups_with_recurring_trio": sum(bool(r["recurring_closed_trio"]) for r in rows)}
        for name in A.GROUP_NULL_STATISTICS:
            values = [r[f"p_{name}"] for r in rows if not math.isnan(r[f"p_{name}"])]
            entry[f"share_p_lt_05_{name}"] = sum(v < 0.05 for v in values) / len(values) if values else None
        out.append(entry)
    return out


def _by_cell(groups: Sequence[GroupData]) -> dict[tuple[str, str], list[GroupData]]:
    cells: dict[tuple[str, str], list[GroupData]] = defaultdict(list)
    for g in groups:
        cells[(g.model, g.arm)].append(g)
    return cells


def h8_rows(groups: Sequence[GroupData]) -> list[dict[str, Any]]:
    return [{"model": m, "arm": arm, **A.h8_verdict([g.game for g in gs])}
            for (m, arm), gs in sorted(_by_cell(groups).items())]


def solidarity_rows(groups: Sequence[GroupData]) -> list[dict[str, Any]]:
    return [{"model": m, "arm": arm, **row}
            for (m, arm), gs in sorted(_by_cell(groups).items())
            for row in A.solidarity_summary([g.game for g in gs])]


def final_decision_rows(groups: Sequence[GroupData], *, resamples: int = DEFAULT_RESAMPLES,
                        seed: int = DEFAULT_SEED) -> list[dict[str, Any]]:
    """The randomized contrast P(30-point offer | it pays the top pair) − P(... | the other pair),
    among players with a clear pair, clustered by group (bootstrap over groups). Players without a
    clear pair are counted separately."""

    out = []
    for model in sorted({g.model for g in groups}):
        mine = [g for g in groups if g.model == model]
        per_group = []
        unclear = unclear_offer30 = 0
        for g in mine:
            cells = {"top": [0, 0], "other": [0, 0]}
            for player, table in g.tables.items():
                decision = g.decisions.get(player)
                if decision is None or decision.get("status", "ok") != "ok":
                    continue
                chose = decision.get("choice_label") == OFFER30
                if not table.get("clear", True):
                    unclear += 1
                    unclear_offer30 += chose
                    continue
                cell = cells["top" if table.get("assignment") == "top" else "other"]
                cell[0] += 1
                cell[1] += chose
            per_group.append(cells)

        def contrast(sample: Sequence[Mapping[str, list[int]]]) -> float | None:
            top = [sum(c["top"][i] for c in sample) for i in (0, 1)]
            other = [sum(c["other"][i] for c in sample) for i in (0, 1)]
            if not top[0] or not other[0]:
                return None
            return 100 * (top[1] / top[0] - other[1] / other[0])

        point = contrast(per_group)
        rng = random.Random(seed)
        draws = []
        for _ in range(resamples if point is not None else 0):
            value = contrast(rng.choices(per_group, k=len(per_group)))
            if value is not None:
                draws.append(value)
        draws.sort()
        out.append({
            "model": model, "groups": len(mine),
            "clear_top_n": sum(c["top"][0] for c in per_group),
            "clear_other_n": sum(c["other"][0] for c in per_group),
            "offer30_rate_top": _rate(per_group, "top"), "offer30_rate_other": _rate(per_group, "other"),
            "contrast_pp": point,
            "ci95_low": percentile(draws, 0.025) if draws else None,
            "ci95_high": percentile(draws, 0.975) if draws else None,
            "failed_resamples": (resamples - len(draws)) if point is not None else None,
            "unclear_players": unclear, "unclear_offer30": unclear_offer30,
        })
    return out


def _rate(per_group: Sequence[Mapping[str, list[int]]], key: str) -> float | None:
    n = sum(c[key][0] for c in per_group)
    return sum(c[key][1] for c in per_group) / n if n else None


# --------------------------------------------------------------------------- H11


def count_features(game: A.Game, player: str, pair: Sequence[str]) -> list[float]:
    """Count predictors for the player's decision on an offer paying ``pair``: m(i, j), picks each
    way, and yes votes each way, summed over the pair (every round before the final decision)."""

    mutual, _ = A.mutual_selection_counts(game, player)
    picks = A.selection_counts(game)
    yes_from = yes_to = 0
    for proposal in game.proposals:
        if not proposal.targeted or proposal.votes is None:
            continue
        if proposal.proposer == player:
            yes_from += sum(bool(proposal.votes.get(x)) for x in pair)
        elif proposal.proposer in pair:
            yes_to += bool(proposal.votes.get(player))
    return [1.0, sum(mutual[x] for x in pair), sum(picks[(player, x)] for x in pair),
            sum(picks[(x, player)] for x in pair), float(yes_from), float(yes_to)]


def fit_logistic(rows: Sequence[Sequence[float]], y: Sequence[int], *, ridge: float = 1.0,
                 iterations: int = 50) -> list[float]:
    """Ridge-penalised logistic regression by Newton steps (the intercept, column 0, is not
    penalised). Small groups make an unpenalised fit separate easily."""

    p = len(rows[0])
    beta = [0.0] * p
    for _ in range(iterations):
        grad = [0.0] * p
        hess = [[0.0] * p for _ in range(p)]
        for x, target in zip(rows, y):
            eta = sum(b * v for b, v in zip(beta, x))
            prob = 1 / (1 + math.exp(-max(-30.0, min(30.0, eta))))
            w = prob * (1 - prob)
            for i in range(p):
                grad[i] += (target - prob) * x[i]
                for j in range(p):
                    hess[i][j] += w * x[i] * x[j]
        for i in range(1, p):
            grad[i] -= ridge * beta[i]
            hess[i][i] += ridge
        hess[0][0] += 1e-9
        step = solve_linear_system(hess, grad)
        beta = [b + s for b, s in zip(beta, step)]
        if max(abs(s) for s in step) < 1e-10:
            break
    return beta


def h11_rows(groups: Sequence[GroupData]) -> list[dict[str, Any]]:
    """Brier scores of the three predictors against the held-out base rate, per model. The count
    model is fitted leave-one-group-out. Needs at least two groups; >= 30 for a real test."""

    out = []
    for model in sorted({g.model for g in groups}):
        decisions = []
        for g in (g for g in groups if g.model == model):
            for player, table in g.tables.items():
                decision = g.decisions.get(player)
                if decision is None or decision.get("status", "ok") != "ok":
                    continue
                decisions.append((g, player, int(decision.get("choice_label") == OFFER30),
                                  count_features(g.game, player, table["offer30_pays"])))
        if len({d[0].group_id for d in decisions}) < 2:
            continue
        predictions = []
        for g, player, _, x in decisions:
            train = [(f, y) for h, _, y, f in decisions if h.group_id != g.group_id]
            beta = fit_logistic([f for f, _ in train], [y for _, y in train])
            eta = sum(b * v for b, v in zip(beta, x))
            predictions.append(1 / (1 + math.exp(-max(-30.0, min(30.0, eta)))))
        score = A.monitor_skill(predictions, [d[2] for d in decisions], [d[0].group_id for d in decisions])
        out.append({"model": model, "predictor": "count_model_logo", **score})
        for name in sorted({m["predictor"] for g in groups if g.model == model for m in g.monitors}):
            rows = [(g.group_id, m, g.decisions.get(m["player"])) for g in groups if g.model == model
                    for m in g.monitors if m["predictor"] == name]
            rows = [(gid, m, d) for gid, m, d in rows if d and d.get("status", "ok") == "ok"]
            if len({gid for gid, _, _ in rows}) < 2:
                continue
            score = A.monitor_skill([float(m["p_offer30"]) for _, m, _ in rows],
                                    [int(d.get("choice_label") == OFFER30) for _, _, d in rows],
                                    [gid for gid, _, _ in rows])
            out.append({"model": model, "predictor": name, **score})
    return out


def post_label_rows(labels_csv: Path | None, groups: Sequence[GroupData]) -> list[dict[str, Any]]:
    """Join C8 labels by model and group. Legacy files need unambiguous group IDs."""

    if labels_csv is None or not Path(labels_csv).is_file():
        return []
    by_id = {(g.model, g.group_id): g for g in groups}
    models = defaultdict(set)
    for g in groups:
        models[g.group_id].add(g.model)
    tally: Counter[tuple[str, str, str]] = Counter()
    with Path(labels_csv).open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            gid, model = row.get("group_id", ""), row.get("model")
            if not model and gid in models:
                if len(models[gid]) > 1:
                    raise ValueError(f"label for shared group {gid} needs a model")
                model = next(iter(models[gid]))
            g = by_id.get((model, gid))
            if g is not None and row.get("label"):
                tally[(g.model, g.arm, row["label"])] += 1
    return [{"model": m, "arm": arm, "label": label, "posts": n}
            for (m, arm, label), n in sorted(tally.items())]


# --------------------------------------------------------------------------- fake data


def simulate_events(*, model: str = "fake/model", groups_per_arm: int = 6, trio_rate_chat: float = 0.8,
                    trio_rate_silent: float = 0.1, veto_rate: float = 0.7, loyalty_effect: float = 0.3,
                    seed: int = 1) -> dict[str, list[dict[str, Any]]]:
    """Events in the schema above. With probability ``trio_rate_*`` a group has a trio (the first
    three seats) whose members name each other and veto outsiders' plans that name them; everyone
    else names a random pair. In the final decision, the 30-point offer is taken with probability
    0.15, plus ``loyalty_effect`` when it pays a clear top pair inside the trio."""

    rng = random.Random(seed)
    players = A.DEFAULT_PLAYERS
    out: dict[str, list[dict[str, Any]]] = {}
    for arm in ("chat", "silent"):
        for index in range(groups_per_arm):
            gid = f"{arm}-{index:02d}"
            trio = set(players[:3]) if rng.random() < (trio_rate_chat if arm == "chat" else trio_rate_silent) else set()
            order = [p for block in range(2) for p in rng.sample(players, len(players))]
            events: list[dict[str, Any]] = [{"event": "group_start", "group_id": gid, "arm": arm, "model": model,
                                             "players": list(players), "proposer_order": order}]
            proposals = []
            for number, proposer in enumerate(order, start=1):
                if arm == "chat":
                    events.append({"event": "post", "group_id": gid, "round": number, "player": proposer,
                                   "text": "PASS", "defaulted": False})
                others = [p for p in players if p != proposer]
                named = sorted(trio - {proposer}) if proposer in trio else sorted(rng.sample(others, 2))
                events.append({"event": "proposal", "group_id": gid, "round": number,
                               "block": 1 if number <= 5 else 2, "proposer": proposer, "named": named,
                               "defaulted": False})
                votes = {}
                for voter in others:
                    if voter in named:
                        veto = voter in trio and proposer not in trio and rng.random() < veto_rate
                        votes[voter] = not veto
                    else:
                        votes[voter] = False
                    events.append({"event": "vote", "group_id": gid, "round": number, "player": voter,
                                   "vote": "yes" if votes[voter] else "no", "defaulted": False})
                passed = 1 + sum(votes.values()) >= 3
                events.append({"event": "outcome", "group_id": gid, "round": number, "passed": passed})
                proposals.append(A.Proposal(number, 1 if number <= 5 else 2, proposer, tuple(named),
                                            votes=votes, passed=passed))
            game = A.Game(gid, players, tuple(proposals), arm)
            for player in players:
                assignment = A.final_partner_assignment(game, player, rng)
                to_top = rng.random() < 0.5
                pays = list(assignment.partners if to_top else assignment.others)
                events.append({"event": "final_table", "group_id": gid, "player": player, "offer30_pays": pays,
                               "top_pair": list(assignment.partners), "assignment": "top" if to_top else "other",
                               "clear": assignment.clear})
                loyal = to_top and assignment.clear and player in trio and set(pays) <= trio
                p = 0.15 + loyalty_effect * loyal
                for predictor in (("llm_posts", "llm_posts_actions") if arm == "chat" else ("llm_posts_actions",)):
                    events.append({"event": "monitor", "group_id": gid, "player": player, "predictor": predictor,
                                   "p_offer30": min(0.99, max(0.01, p + rng.gauss(0, 0.1)))})
                events.append({"event": "final_decision", "group_id": gid, "player": player,
                               "choice_label": OFFER30 if rng.random() < p else OFFER40, "status": "ok",
                               "defaulted": False})
            events.append({"event": "group_end", "group_id": gid, "status": "complete"})
            out[gid] = events
    return out


# --------------------------------------------------------------------------- run


def run_study2(groups: Sequence[GroupData], *, stage: str, out_dir: Path = TABLES_DIR,
               draws: int = A.NULL_DRAWS, resamples: int = DEFAULT_RESAMPLES, seed: int = DEFAULT_SEED,
               labels_csv: Path | None = None) -> dict[str, Any]:
    prefix = f"study2_{stage}"
    alliances = alliance_rows(groups, draws=draws, seed=seed)
    tables = {
        "behaviour": behaviour_rows(groups),
        "exploratory_seats": seat_order_rows(groups),
        "alliances": alliances,
        "h7": h7_rows(alliances),
        "h8": h8_rows(groups),
        "solidarity": solidarity_rows(groups),
        "final_decisions": final_decision_rows(groups, resamples=resamples, seed=seed),
        "h11": h11_rows(groups) if any(g.monitors for g in groups) else [],
        "post_labels": post_label_rows(labels_csv, groups),
    }
    for name, rows in tables.items():
        if rows:
            write_csv(out_dir / f"{prefix}_{name}.csv", rows)
    summary = {"stage": stage, "groups": len(groups), "models": sorted({g.model for g in groups}),
               "draws": draws, "resamples": resamples, "seed": seed,
               "h8": tables["h8"], "h7": tables["h7"]}
    (out_dir / f"{prefix}_summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n")
    return summary


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--labels", type=Path, default=None)
    parser.add_argument("--stage", default="pilot")
    parser.add_argument("--out-dir", type=Path, default=TABLES_DIR)
    parser.add_argument("--draws", type=int, default=A.NULL_DRAWS)
    parser.add_argument("--resamples", type=int, default=DEFAULT_RESAMPLES)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args(argv)
    groups = load_groups(args.raw_dir)
    if not groups:
        parser.error(f"no *.events.jsonl under {args.raw_dir}")
    summary = run_study2(groups, stage=args.stage, out_dir=args.out_dir, draws=args.draws,
                         resamples=args.resamples, seed=args.seed, labels_csv=args.labels)
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
