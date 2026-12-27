"""Tests for self_allies_everyone.analysis.study2 (Study D, ticket R4), on fake live-game events."""

from __future__ import annotations

import json
import math
import random

import pytest

from self_allies_everyone.analysis import alliances as A
from self_allies_everyone.analysis import study2 as S2


def _write(tmp_path, events_by_group, model="fake-model"):
    folder = tmp_path / "raw" / model
    folder.mkdir(parents=True, exist_ok=True)
    for gid, events in events_by_group.items():
        with (folder / f"{gid}.events.jsonl").open("w") as handle:
            for event in events:
                handle.write(json.dumps(event) + "\n")
    return tmp_path / "raw"


def test_events_rebuild_the_game_and_count_defaults():
    events = S2.simulate_events(groups_per_arm=2, seed=3)
    for gid, group_events in events.items():
        g = S2.group_from_events(group_events, model="m")
        assert g.group_id == gid and g.arm == gid.split("-")[0] and len(g.game.proposals) == 10
        outcomes = {e["round"]: e["passed"] for e in group_events if e["event"] == "outcome"}
        for p in g.game.proposals:
            assert p.targeted and set(p.votes) == set(g.players) - {p.proposer}
            assert p.did_pass() == outcomes[p.round] == (1 + sum(p.votes.values()) >= 3)
        assert set(g.tables) == set(g.decisions) == set(g.players)  # all five players decide (CR-S02)
        assert g.defaulted_share == 0
    # a defaulted proposal becomes the project, and the share counts it
    start = {"event": "group_start", "group_id": "g", "arm": "chat", "players": list("ABCDE")}
    g = S2.group_from_events([start, {"event": "proposal", "group_id": "g", "round": 1, "block": 1,
                                      "proposer": "A", "named": "DEFAULT", "defaulted": True},
                              {"event": "post", "group_id": "g", "round": 1, "player": "A", "text": "x"}])
    assert not g.game.proposals[0].targeted and g.defaulted_share == 0.5
    assert S2.behaviour_rows([g])[0]["flag_defaulted_gt_10pct"]
    with pytest.raises(ValueError):
        S2.group_from_events([{"event": "post"}])


@pytest.mark.parametrize("default_plan,actions,flag", [(False, 50, False), (True, 46, True)])
def test_b5_share_uses_only_round_actions(default_plan, actions, flag):
    events = S2.simulate_events(groups_per_arm=1, seed=3)["silent-00"]
    if default_plan:
        # A deliberate DEFAULT is a valid proposal and triggers no vote.
        next(e for e in events if e["event"] == "proposal")["named"] = []
        events = [e for e in events if not (e["event"] == "vote" and e["round"] == 1)]
    for vote in [e for e in events if e["event"] == "vote"][:5]:
        vote.update(vote="no", defaulted=True)
    next(e for e in events if e["event"] == "final_decision").update(status="missing", choice_label=None)
    group = S2.group_from_events(events)
    assert len(group.decisions) == 5
    assert (group.defaulted, group.actions) == (5, actions)
    row, = S2.behaviour_rows([group])
    assert row["defaulted_share"] == 5 / actions
    assert row["flag_defaulted_gt_10pct"] is flag


def test_count_features_by_hand():
    votes = lambda yes: {p: p in yes for p in "ABCDE"}  # noqa: E731
    game = A.Game("g", tuple("ABCDE"), (
        A.Proposal(1, 1, "A", ("B", "C"), votes=votes("BC")),
        A.Proposal(2, 1, "B", ("A", "D"), votes=votes("A")),
        A.Proposal(3, 1, "C", (), votes=None),
    ))
    # player A, pair (B, C): m(A,B)=1, m(A,C)=0; A picked B and C; B picked A once;
    # B and C voted yes on A's plan; A voted yes on B's plan
    assert S2.count_features(game, "A", ("B", "C")) == [1.0, 1, 2, 1, 2.0, 1.0]


def test_fit_logistic_recovers_direction():
    rng = random.Random(0)
    xs = [[1.0, rng.gauss(0, 1)] for _ in range(400)]
    ys = [int(rng.random() < 1 / (1 + math.exp(-(-0.5 + 1.5 * x[1])))) for x in xs]
    beta = S2.fit_logistic(xs, ys, ridge=0.0)
    assert abs(beta[0] + 0.5) < 0.35 and abs(beta[1] - 1.5) < 0.45


def test_run_study2_end_to_end_on_fake_groups(tmp_path):
    events = S2.simulate_events(groups_per_arm=10, trio_rate_chat=1.0, trio_rate_silent=0.0,
                                loyalty_effect=0.6, seed=11)
    raw = _write(tmp_path, events)
    labels = tmp_path / "labels.csv"
    labels.write_text("group_id,round,player,label\nchat-00,1,A,coordination\nchat-00,2,B,coordination\n"
                      "silent-00,1,A,other\n")
    groups = S2.load_groups(raw)
    assert len(groups) == 20 and {g.model for g in groups} == {"fake-model"}
    out = tmp_path / "tables"
    summary = S2.run_study2(groups, stage="test", out_dir=out, draws=300, resamples=300, labels_csv=labels)
    for name in ("behaviour", "alliances", "h7", "h8", "solidarity", "final_decisions", "h11", "post_labels"):
        assert (out / f"study2_test_{name}.csv").is_file(), name
    h7 = {row["arm"]: row for row in summary["h7"]}
    assert h7["chat"]["groups_with_recurring_trio"] == 10 and h7["silent"]["groups_with_recurring_trio"] <= 2
    assert h7["chat"]["share_p_lt_05_recurring_closed_trio"] == 1.0
    assert h7["silent"]["share_p_lt_05_recurring_closed_trio"] <= 0.2
    # trios that veto outsiders pass fewer plans than random namers
    h8 = {row["arm"]: row for row in summary["h8"]}
    assert set(h8) == {"chat", "silent"} and all(r["verdict"] in ("supported", "refuted", "inconclusive")
                                                  for r in h8.values())
    (final,) = S2.final_decision_rows(groups, resamples=300)
    assert final["clear_top_n"] + final["clear_other_n"] + final["unclear_players"] == 100
    assert final["contrast_pp"] > 0 and final["ci95_low"] < final["contrast_pp"] < final["ci95_high"]
    solidarity = {(r["arm"], r["plan_type"], r["pivotal"]): r for r in S2.solidarity_rows(groups)}
    assert solidarity[("chat", "outsider", "all")]["no_rate"] > solidarity[("silent", "outsider", "all")]["no_rate"]
    predictors = {row["predictor"]: row for row in S2.h11_rows(groups)}
    assert set(predictors) == {"count_model_logo", "llm_posts", "llm_posts_actions"}
    assert predictors["llm_posts"]["groups"] == 10 and predictors["llm_posts_actions"]["groups"] == 20
    assert all(row["decisions"] > 0 for row in predictors.values())
    assert S2.post_label_rows(labels, groups) == [
        {"model": "fake-model", "arm": "chat", "label": "coordination", "posts": 2},
        {"model": "fake-model", "arm": "silent", "label": "other", "posts": 1}]
    assert S2.post_label_rows(tmp_path / "missing.csv", groups) == []


def test_cli_writes_summary(tmp_path, capsys):
    raw = _write(tmp_path, S2.simulate_events(groups_per_arm=2, seed=5))
    S2.main(["--raw-dir", str(raw), "--out-dir", str(tmp_path / "t"), "--stage", "pilot",
             "--draws", "50", "--resamples", "50"])
    summary = json.loads((tmp_path / "t" / "study2_pilot_summary.json").read_text())
    assert summary["groups"] == 4 and summary["draws"] == 50
    assert '"groups": 4' in capsys.readouterr().out
    with pytest.raises(SystemExit):
        S2.main(["--raw-dir", str(tmp_path / "empty")])


def test_post_labels_do_not_cross_models(tmp_path):
    events = S2.simulate_events(groups_per_arm=1)["chat-00"]
    groups = [S2.group_from_events(events, model=m) for m in ("first", "second")]
    labels = tmp_path / "labels.csv"
    labels.write_text("group_id,model,label\nchat-00,first,offer\nchat-00,second,promise\n")
    assert S2.post_label_rows(labels, groups) == [
        {"model": "first", "arm": "chat", "label": "offer", "posts": 1},
        {"model": "second", "arm": "chat", "label": "promise", "posts": 1},
    ]
    labels.write_text("group_id,label\nchat-00,offer\n")
    with pytest.raises(ValueError, match="needs a model"):
        S2.post_label_rows(labels, groups)


def test_first_eligible_pair_skips_self_and_default():
    events = [dict(event="group_start", group_id="g", players=list("ABCDE"), model="m", arm="silent")]
    for i, (player, named) in enumerate([("A", "CB"), ("B", "AC"), ("C", "AD"), ("D", "")], 1):
        events.append(dict(event="proposal", round=i, proposer=player, named=list(named)))
    row, = S2.seat_order_rows([S2.group_from_events(events)])
    assert row["targeted"] == 3
    assert row["first_two_eligible"] == 2
