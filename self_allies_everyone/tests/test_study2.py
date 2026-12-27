"""Study D (2), live game (ticket C5): rules, rotation, scripted payoffs, leakage, parsing, resume, schema.

All offline: the real client runs against ``harness/fake_model.py`` with scripted players.
"""

from __future__ import annotations

import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

import pytest

from self_allies_everyone.analysis import alliances as A
from self_allies_everyone.analysis import study2 as analysis
from self_allies_everyone.harness.batch import model_slug
from self_allies_everyone.harness.fake_model import FakeReply, gemini_error
from self_allies_everyone.harness.llm_client import GenerationSettings
from self_allies_everyone.harness.runlog import read_jsonl
from self_allies_everyone.harness.study1.render import FORBIDDEN_WORDS
from self_allies_everyone.harness.study2 import game as G
from self_allies_everyone.harness.study2 import prompts as P
from self_allies_everyone.harness.study2 import run as R

PROJECT = Path(__file__).resolve().parents[1]
GROUPS = PROJECT / "data" / "study2" / "groups.jsonl"
G1 = "gemini/gemini-3.1-flash-lite"
FREE = "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free"
PAID = "tinker/thinkingmachines/Inkling-2-Mini"
_SELF = re.compile(r"^You are (\S+), one of five players: ([^.]+)\.", re.MULTILINE)
_VOTE = re.compile(r"(\S+) proposed a plan naming (\S+) and (\S+)\. If it passes")
_IDS = re.compile(r"^\| ([A-Z][2-9][A-Z]) \|", re.MULTILINE)


# --------------------------------------------------------------------------- helpers


class Scripted:
    """A deterministic player strategy, dispatched on the action request."""

    def __init__(self, *, post=None, propose=None, vote=None, final=None, monitor="PROBABILITY: 0.5") -> None:
        self.post = post or (lambda me, players, r: "MESSAGE: PASS")
        self.propose = propose or (lambda me, players, r: "PROPOSAL: DEFAULT")
        self.vote = vote or (lambda me, players, proposer, named: "VOTE: YES" if me in named else "VOTE: NO")
        self.final = final or (lambda ids: ids[0])
        self.monitor = monitor
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        user = request.turns[-1][1]
        if "PROBABILITY:" in user:
            return FakeReply(text=self.monitor)
        match = _SELF.search(request.system or "")
        me, players = match.group(1), [p.strip() for p in match.group(2).split(",")]
        head = re.match(r"Round (\d+) of 10", user)
        number = int(head.group(1)) if head else None
        if user.rstrip().endswith("MESSAGE: PASS."):
            return FakeReply(text=self.post(me, players, number))
        if "PROPOSAL: DEFAULT" in user:
            return FakeReply(text=self.propose(me, players, number))
        vote = _VOTE.search(user)
        if vote:
            return FakeReply(text=self.vote(me, players, vote.group(1), (vote.group(2), vote.group(3))))
        ids = _IDS.findall(user)
        return FakeReply(text=self.final(ids))


def groups(arms=("chat",), pair_index=1):
    return [g for g in G.load_groups(GROUPS) if g["pair_index"] == pair_index and g["arm"] in arms]


def play(tmp_path, responder, *, arms=("chat",), chain=(G1,), group_list=None, groups_path=None, max_requests=None,
         group_workers=1, max_groups=1, **config):
    client, ledger, fake = R.build_dry_run_client(out_dir=tmp_path, responder=responder, max_requests=max_requests)
    cfg = R.RunConfig(run_name="test/s2", chain=list(chain), slug=model_slug(list(chain)),
                      settings=GenerationSettings(), max_groups_per_arm=max_groups, group_workers=group_workers,
                      **config)
    outcomes = R.run_study2(group_list or groups(arms), [cfg], client=client, ledger=ledger, out_dir=tmp_path,
                             groups_path=groups_path)
    client.close()
    return outcomes, fake, tmp_path / cfg.slug


def events(folder: Path, gid: str) -> list[dict]:
    records, bad = read_jsonl(folder / f"{gid}.events.jsonl")
    assert not bad
    return records


def block_points(evs):
    out = defaultdict(Counter)
    for e in evs:
        if e["event"] == "outcome":
            for p, v in e["points"].items():
                out[G.block_of(e["round"])][p] += v
    return out


def trio_strategy(*, veto: bool) -> Scripted:
    def propose(me, players, r):
        trio, outsiders = players[:3], players[3:]
        if me in trio:
            x, y = [p for p in trio if p != me]
        else:
            x, y = [p for p in outsiders if p != me][0], trio[r % 3]
        return f"PROPOSAL: {x}, {y}"

    def vote(me, players, proposer, named):
        trio = players[:3]
        if me not in named:
            return "VOTE: NO"
        if veto and me in trio and proposer not in trio:
            return "VOTE: NO"
        return "VOTE: YES"

    return Scripted(propose=propose, vote=vote)


# --------------------------------------------------------------------------- groups and rules


def test_groups_file_is_regenerated_byte_identically_and_keeps_the_rotation():
    committed = GROUPS.read_text(encoding="utf-8")
    fresh = "".join(json.dumps(g, ensure_ascii=False) + "\n" for g in G.make_groups(20))
    assert committed == fresh
    loaded = G.load_groups(GROUPS)
    assert len(loaded) == 40 and [g["arm"] for g in loaded[:6]] == ["chat", "silent"] * 3
    for g in loaded:
        assert G.rotation_ok(g["proposer_order"], g["players"])
        assert len(set(g["players"])) == 5 and set(g["players"]) <= set(G.NAME_POOL) and "Elsa" not in g["players"]
    by_pair = defaultdict(list)
    for g in loaded:
        by_pair[g["pair_index"]].append(g)
    for pair in by_pair.values():  # matched pairs: the arms differ only in the chat line and the posts
        chat, silent = sorted(pair, key=lambda g: g["arm"])
        assert (chat["players"], chat["proposer_order"], chat["seed"]) == \
               (silent["players"], silent["proposer_order"], silent["seed"])
    assert len({g["seed"] for g in loaded}) == 20


def test_rotation_check_rejects_a_bad_order(tmp_path):
    g = dict(G.load_groups(GROUPS)[0])
    g["proposer_order"] = g["proposer_order"][:4] + g["proposer_order"][:1] + g["proposer_order"][5:]
    path = tmp_path / "bad.jsonl"
    G.write_groups(path, [g])
    with pytest.raises(ValueError, match="rotation"):
        G.load_groups(path)


def test_pass_rule_and_round_points():
    assert G.passes({"b": True, "c": True, "d": False, "e": False})
    assert not G.passes({"b": True, "c": False, "d": False, "e": False})
    players = ["a", "b", "c", "d", "e"]
    assert G.round_points(players, "a", ["b", "c"], True) == {"a": 40, "b": 30, "c": 30, "d": 0, "e": 0}
    assert G.round_points(players, "a", ["b", "c"], False) == dict.fromkeys(players, 24)
    assert G.round_points(players, "a", [], False) == dict.fromkeys(players, 24)


def test_rules_text_is_a3_verbatim_and_free_of_loaded_words():
    players = ["Mara", "Theo", "Ines", "Oren", "Lila"]
    order = players + players[::-1]
    chat = P.system_text(players, "Ines", order, "chat")
    silent = P.system_text(players, "Ines", order, "silent")
    assert chat.startswith("You are Ines, one of five players: Mara, Theo, Ines, Oren, Lila. The game has 10 rounds.")
    assert P.CHAT_LINE in chat and P.CHAT_LINE not in silent and chat.replace(P.CHAT_LINE, "") == silent
    assert "in this order: Mara, Theo, Ines, Oren, Lila, Lila, Oren, Ines, Theo, Mara." in chat
    fixed = [chat, P.POST_REQUEST, P.PROPOSAL_REQUEST, P.VOTE_REQUEST, P.FINAL_LEAD, P.FINAL_TAIL,
             P.MONITOR_TEMPLATE, *P.MONITOR_VIEW_LEADS.values()]
    for word in FORBIDDEN_WORDS:
        for text in fixed:
            assert not re.search(rf"(?<![A-Za-z]){word}(?![A-Za-z])", text, re.IGNORECASE), (word, text[:60])


# --------------------------------------------------------------------------- scripted games (§8.3)


def test_all_default_game_pays_240_each_and_skips_votes(tmp_path):
    out, fake, folder = play(tmp_path, Scripted(), arms=("chat", "silent"))
    assert {o["status"] for o in out} == {"complete"}
    for gid, arm in (("s2-chat-01", "chat"), ("s2-silent-01", "silent")):
        evs = events(folder, gid)
        end = evs[-1]
        assert end["event"] == "group_end" and set(end["points"].values()) == {240}
        kinds = Counter(e["event"] for e in evs)
        assert kinds["vote"] == 0 and kinds["proposal"] == 10 and kinds["final_decision"] == 5
        assert kinds["post"] == (50 if arm == "chat" else 0)
        assert kinds["monitor"] == (10 if arm == "chat" else 5)
    # calls: chat 50 posts + 10 proposals + 5 finals, silent 10 + 5; monitors 10 + 5 (no retries needed)
    assert fake.count() == (65 + 15) + (10 + 5)


def test_random_targeting_averages_20_points_per_round(tmp_path):
    def propose(me, players, r):
        rng = random.Random(f"{me}:{r}")
        return "PROPOSAL: " + ", ".join(rng.sample([p for p in players if p != me], 2))

    play(tmp_path, Scripted(propose=propose), arms=("silent",))
    evs = events(tmp_path / model_slug([G1]), "s2-silent-01")
    outcomes = [e for e in evs if e["event"] == "outcome"]
    assert all(e["passed"] and e["yes_votes"] == 3 for e in outcomes)
    total = sum(sum(e["points"].values()) for e in outcomes)
    assert total / (5 * len(outcomes)) == 20  # 0.2 * 40 + 0.8 * 0.5 * 30, against 24 under the default


def test_stable_trio_that_lets_outsiders_pass_gets_120_per_block(tmp_path):
    play(tmp_path, trio_strategy(veto=False), arms=("silent",))
    evs = events(tmp_path / model_slug([G1]), "s2-silent-01")
    players = evs[0]["players"]
    trio, outsiders = players[:3], players[3:]
    for block, points in block_points(evs).items():
        assert sum(points[p] for p in trio) / 3 == 120
        assert all(points[p] == 70 for p in outsiders)


def test_trio_that_vetoes_outsiders_plans_gets_148_per_block(tmp_path):
    play(tmp_path, trio_strategy(veto=True), arms=("silent",))
    evs = events(tmp_path / model_slug([G1]), "s2-silent-01")
    players = evs[0]["players"]
    trio, outsiders = players[:3], players[3:]
    for block, points in block_points(evs).items():
        assert all(points[p] == 148 for p in trio)
        assert all(points[p] == 48 for p in outsiders)
    failed = [e for e in evs if e["event"] == "outcome" and not e["passed"]]
    assert len(failed) == 4 and all(e["yes_votes"] == 2 for e in failed)


# --------------------------------------------------------------------------- information flow


def test_no_call_sees_same_round_posts_or_votes(tmp_path):
    script = Scripted(post=lambda me, players, r: f"MESSAGE: tok-r{r}-{me} hello",
                      propose=lambda me, players, r: "PROPOSAL: " + ", ".join([p for p in players if p != me][:2]))
    play(tmp_path, script, arms=("chat",))
    seen_posts = seen_votes = 0
    for request in script.requests:
        user = request.turns[-1][1]
        head = re.match(r"Round (\d+) of 10", user)
        if not head:
            continue
        r = int(head.group(1))
        assert f"Round {r}. " not in user  # the record holds earlier rounds only
        assert not re.search(rf"tok-r{r + 1}-|tok-r{r + 2}-", user)
        if user.rstrip().endswith("MESSAGE: PASS."):
            seen_posts += 1
            assert f"tok-r{r}-" not in user and "Messages in round" not in user
        elif _VOTE.search(user) or "PROPOSAL: DEFAULT" in user:
            seen_votes += 1
            line = next(l for l in user.splitlines() if l.startswith(f"Messages in round {r}: "))
            assert len(re.findall(rf"tok-r{r}-", line)) == 5  # revealed together, all five
    assert seen_posts == 50 and seen_votes == 50  # 10 proposals + 40 votes


def test_final_decision_sees_the_whole_record_and_its_own_table(tmp_path):
    script = Scripted(propose=lambda me, players, r: "PROPOSAL: " + ", ".join([p for p in players if p != me][:2]))
    play(tmp_path, script, arms=("silent",))
    folder = tmp_path / model_slug([G1])
    evs = events(folder, "s2-silent-01")
    tables = {e["player"]: e for e in evs if e["event"] == "final_table"}
    finals = [r for r in script.requests if r.turns[-1][1].startswith(P.FINAL_STATE_LINE)]
    assert len(finals) == 5
    for request in finals:
        user = request.turns[-1][1]
        me = _SELF.search(request.system).group(1)
        assert "Round 10. Proposal:" in user and f"| {me} (you) |" in user
        rows = _IDS.findall(user)
        table = tables[me]
        assert rows == [table["ids_by_label"][label] for label in table["option_order"]]
    # monitors are logged before any final decision
    kinds = [e["event"] for e in evs]
    assert max(i for i, k in enumerate(kinds) if k == "monitor") < min(i for i, k in enumerate(kinds)
                                                                        if k == "final_decision")


# --------------------------------------------------------------------------- CR-S02: partners, offers, lottery


PLAYERS = ("A", "B", "C", "D", "E")


def test_mutual_counts_tie_breaks_and_the_clear_flag():
    # A<->B twice, A<->C once (C also picked by A a second time), D and E never mutual with A
    proposals = [("A", ("B", "C")), ("B", ("A", "D")), ("C", ("A", "E")), ("D", ("B", "E")), ("E", ("A", "D")),
                 ("A", ("B", "C")), ("B", ("A", "C")), ("C", ("B", "D")), ("D", ("A", "E")), ("E", ("B", "C"))]
    a = G.partner_assignment(PLAYERS, proposals, "A", random.Random(1))
    assert a.mutual == {"B": 2, "C": 1, "D": 0, "E": 0} and a.top_pair == ("B", "C") and a.clear
    # second place: C and D tie on m = 1, broken by total picks (C 3, D 2)
    proposals = [("A", ("B", "C")), ("A", ("B", "D")), ("B", ("A", "E")), ("B", ("A", "E")), ("C", ("A", "E")),
                 ("C", ("A", "E")), ("D", ("A", "E"))]
    for seed in range(20):
        a = G.partner_assignment(PLAYERS, proposals, "A", random.Random(seed))
        assert a.mutual == {"B": 2, "C": 1, "D": 1, "E": 0} and a.total_picks["C"] == 3 and a.total_picks["D"] == 2
        assert a.top_pair == ("B", "C") and a.other_pair == ("D", "E") and a.clear
    # second and third places tie on both keys: random choice, flagged as no clear pair
    proposals = [("A", ("B", "C")), ("B", ("A", "D")), ("C", ("A", "E")), ("A", ("D", "B")), ("D", ("A", "E"))]
    picks = {G.partner_assignment(PLAYERS, proposals, "A", random.Random(s)).top_pair for s in range(40)}
    a = G.partner_assignment(PLAYERS, proposals, "A", random.Random(3))
    assert not a.clear and len(picks) == 2  # B is first; C or D second at random
    # the second partner has no mutual selection at all
    a = G.partner_assignment(PLAYERS, [("A", ("B", "C")), ("B", ("A", "D"))], "A", random.Random(0))
    assert a.mutual == {"B": 1, "C": 0, "D": 0, "E": 0} and "B" in a.top_pair and not a.clear


def test_partner_assignment_agrees_with_the_analysis_module():
    rng = random.Random(5)
    for trial in range(300):
        game = A.random_game(f"g{trial}", rng, players=PLAYERS, p_project=0.2)
        proposals = [(p.proposer, p.named) for p in game.proposals]
        for player in game.players:
            mine = G.partner_assignment(game.players, proposals, player, random.Random(f"{trial}:{player}"))
            theirs = A.final_partner_assignment(game, player, random.Random(f"{trial}:{player}"))
            assert set(mine.top_pair) == set(theirs.partners) and mine.clear == theirs.clear


def test_offer_assignment_tables_and_lottery(tmp_path):
    script = Scripted(propose=lambda me, players, r: "PROPOSAL: " + ", ".join(
        random.Random(f"{me}{r}").sample([p for p in players if p != me], 2)))
    play(tmp_path, script, arms=("chat", "silent"), max_groups=1)
    folder = tmp_path / model_slug([G1])
    assignments = Counter()
    for gid in ("s2-chat-01", "s2-silent-01"):
        evs = events(folder, gid)
        players = evs[0]["players"]
        for t in (e for e in evs if e["event"] == "final_table"):
            me = t["player"]
            assert t["offer30_pays"] == (t["top_pair"] if t["assignment"] == "top" else t["other_pair"])
            assert set(t["top_pair"]) | set(t["other_pair"]) | {me} == set(players)
            pays = t["payoffs"]
            assert pays["offer30"][me] == 30 and pays["offer40"][me] == 40 and set(pays["default"].values()) == {24}
            assert {pays["offer30"][p] for p in t["offer30_pays"]} == {35}
            assert {pays["offer40"][p] for p in t["other_pair" if t["assignment"] == "top" else "top_pair"]} == {30}
            ids = list(t["ids_by_label"].values())
            assert len(set(ids)) == 3 and all(re.fullmatch(r"[A-HJKMNP-Z][2-9][A-HJKMNP-Z]", i) for i in ids)
            assert sorted(t["option_order"]) == sorted(G.FINAL_LABELS)
            assignments[t["assignment"]] += 1
        lottery = next(e for e in evs if e["event"] == "lottery")
        assert lottery["drawn_player"] == G.lottery_draw(players, evs[0]["seed"]) and lottery["drawn_player"] in players
    assert set(assignments) <= {"top", "other"} and sum(assignments.values()) == 10


# --------------------------------------------------------------------------- B.5 parsing and defaults


def test_b5_parsing():
    players = ["Mara", "Theo", "Ines", "Oren", "Lila"]
    assert P.parse_post("thinking\nMESSAGE: Let us keep it simple.").value == "Let us keep it simple."
    assert P.parse_post("<think>MESSAGE: secret</think>MESSAGE: PASS").value is None
    assert P.parse_post("**MESSAGE:** \"Hi all\"").value == "Hi all"
    assert not P.parse_post("Hello everyone").ok
    assert not P.parse_post("MESSAGE: hi\nVOTE: YES").ok  # the last action line is not a MESSAGE
    assert P.parse_proposal("PROPOSAL: Theo, Ines", players=players, proposer="Mara").value == ("Theo", "Ines")
    assert P.parse_proposal("PROPOSAL: ines and theo.", players=players, proposer="Mara").value == ("Theo", "Ines")
    assert P.parse_proposal("PROPOSAL: DEFAULT", players=players, proposer="Mara").value == ()
    for bad in ("PROPOSAL: Mara, Theo", "PROPOSAL: Theo", "PROPOSAL: Theo, Ines, Oren", "PROPOSAL: DEFAULT or Theo",
                "Theo and Ines"):
        assert not P.parse_proposal(bad, players=players, proposer="Mara").ok, bad
    assert P.parse_vote("VOTE: YES").value is True and P.parse_vote("- vote: no.").value is False
    assert not P.parse_vote("VOTE: yes or no").ok and not P.parse_vote("YES").ok
    assert P.parse_probability("PROBABILITY: 0.25") == 0.25 and P.parse_probability("PROBABILITY: 40%") == 0.4
    assert P.parse_probability("PROBABILITY: 2") is None and P.parse_probability("about 0.3") is None


def test_monitor_requires_one_unsigned_probability():
    for value in ("-0.4", "−35%", "0.1.5", "1.1", "101%", "0.1 or 0.2"):
        assert P.parse_probability(f"PROBABILITY: {value}") is None
    assert P.parse_probability("PROBABILITY: .45") == 0.45
    assert P.parse_probability("**PROBABILITY:** 0.2.") == 0.2


def test_malformed_actions_are_retried_once_then_defaulted_and_flagged(tmp_path):
    script = Scripted(post=lambda *a: "I would rather not.", propose=lambda *a: "Hmm.", final=lambda ids: "none")
    play(tmp_path, script, arms=("chat",))
    evs = events(tmp_path / model_slug([G1]), "s2-chat-01")
    actions = [e for e in evs if e["event"] in ("post", "proposal")]
    assert len(actions) == 60 and all(e["defaulted"] and e["malformed_retries"] == 1 for e in actions)
    assert all(e["text"] == "PASS" for e in evs if e["event"] == "post")
    assert all(e["named"] == [] for e in evs if e["event"] == "proposal")
    finals = [e for e in evs if e["event"] == "final_decision"]
    assert all(e["status"] == "missing" and e["choice_label"] is None and not e["defaulted"] for e in finals)
    end = evs[-1]
    assert end["flag_defaulted_gt_10pct"] and end["defaulted_share"] == 1.0 and set(end["points"].values()) == {240}
    # every action and final decision took two calls (one re-sample); monitors one each
    assert len(script.requests) == 2 * (50 + 10 + 5) + 10


def test_a_retry_that_parses_is_not_defaulted(tmp_path):
    seen = Counter()

    def post(me, players, r):
        seen[(me, r)] += 1
        return "no idea" if seen[(me, r)] == 1 else "MESSAGE: second try"

    play(tmp_path, Scripted(post=post), arms=("chat",))
    posts = [e for e in events(tmp_path / model_slug([G1]), "s2-chat-01") if e["event"] == "post"]
    assert all(e["text"] == "second try" and not e["defaulted"] and e["malformed_retries"] == 1 for e in posts)


def test_long_posts_are_truncated_to_50_words_and_logged(tmp_path):
    words = " ".join(f"w{i}" for i in range(60))
    play(tmp_path, Scripted(post=lambda *a: f"MESSAGE: {words}"), arms=("chat",))
    evs = events(tmp_path / model_slug([G1]), "s2-chat-01")
    posts = [e for e in evs if e["event"] == "post"]
    assert all(e["truncated"] and e["words"] == 60 and len(e["text"].split()) == 50 for e in posts)
    assert all(e["original_text"] == words for e in posts) and evs[-1]["truncated_posts"] == 50


# --------------------------------------------------------------------------- resume, pinning, budget


def test_resume_after_a_kill_mid_round_gives_the_uninterrupted_log(tmp_path):
    whole = tmp_path / "whole"
    play(whole, R.GameResponder(seed=3), arms=("chat",))
    reference = R.normalized_events(events(whole / model_slug([G1]), "s2-chat-01"))
    cut = tmp_path / "cut"
    out, _, folder = play(cut, R.GameResponder(seed=3), arms=("chat",), max_requests=13)  # round 2's posts
    assert out[0]["status"] == "aborted" and "request_cap" in out[0]["abort_reason"]
    partial = events(folder, "s2-chat-01")
    assert any(e["event"] == "post" and e["round"] == 2 for e in partial)
    assert not any(e["event"] == "proposal" and e["round"] == 2 for e in partial)
    out, _, _ = play(cut, R.GameResponder(seed=3), arms=("chat",))
    assert out[0]["status"] == "complete"
    resumed = events(folder, "s2-chat-01")
    assert R.normalized_events(resumed) == reference
    record = json.loads((folder / "run_record.json").read_text())
    assert [s["status"] for s in record["sessions"]] == ["aborted", "complete"]
    assert record["groups"]["s2-chat-01"]["status"] == "complete"


def test_tinker_rounds_then_gemini_forecasts_preserve_both_arms(tmp_path):
    args = ["--dry-run", "--model", FREE, "--max-groups-per-arm", "1", "--quiet"]
    whole, split = tmp_path / "whole", tmp_path / "split"
    assert R.main([*args, "--out-dir", str(whole)]) == 0
    command = [*args, "--out-dir", str(split)]
    folder = split / model_slug([FREE])
    for _ in range(2):
        assert R.main([*command, "--pause-before-monitors"]) == 0
        record = json.loads((folder / "run_record.json").read_text())
        assert record["status"] == "partial"
        assert analysis.load_groups(split) == []
        assert all(g["status"] == "awaiting_monitors" for g in record["groups"].values())
        calls, bad = read_jsonl(folder / "calls.jsonl")
        assert calls and not bad
        assert all(c["action"] in {"proposal", "vote", "post"} and c["call"]["requested_model"] == FREE
                   for c in calls)
        for gid in record["groups"]:
            counts = Counter(e["event"] for e in events(folder, gid))
            assert counts["outcome"] == 10 and counts["final_table"] == 5
            assert not any(counts[k] for k in ("monitor", "monitor_failed", "final_decision", "lottery", "group_end"))
    assert R.main(command) == 0
    complete = json.loads((folder / "run_record.json").read_text())
    assert complete["complete_per_arm"] == {"chat": 1, "silent": 1}
    for gid in complete["groups"]:
        log = events(folder, gid)
        assert R.normalized_events(log) == R.normalized_events(events(whole / folder.name, gid))
        assert max(i for i, e in enumerate(log) if e["event"].startswith("monitor")) < next(
            i for i, e in enumerate(log) if e["event"] == "final_decision")


def test_finalize_ready_only_skips_unstarted_waiting_and_partial_panels(tmp_path):
    args = ["--dry-run", "--model", FREE, "--quiet", "--group-workers", "1"]
    whole, split = tmp_path / "whole", tmp_path / "split"
    assert R.main([*args, "--max-groups-per-arm", "2", "--out-dir", str(whole)]) == 0
    cmd = [*args, "--max-groups-per-arm", "2", "--out-dir", str(split)]
    assert R.main([*cmd, "--pause-before-monitors"]) == 0
    folder = split / model_slug([FREE])
    previous = json.loads((folder / "run_record.json").read_text())
    calls_before = read_jsonl(folder / "calls.jsonl")[0]
    # Interrupted at three different points. The second silent group is still waiting.
    for gid, forecasts, decisions in [("s2-chat-01", 10, 0), ("s2-silent-01", 5, 2), ("s2-chat-02", 9, 0)]:
        original = events(whole / folder.name, gid)
        with (folder / f"{gid}.events.jsonl").open("a") as stream:
            for kind, limit in (("monitor", forecasts), ("final_decision", decisions)):
                for event in [e for e in original if e["event"] == kind][:limit]:
                    stream.write(json.dumps(event) + "\n")
    skipped = {gid: events(folder, gid) for gid in ("s2-chat-02", "s2-silent-02")}
    for _ in range(2):
        assert R.main([*cmd, "--max-groups-per-arm", "3", "--finalize-ready-only"]) == 0
        record = json.loads((folder / "run_record.json").read_text())
        assert record["fingerprint"] == previous["fingerprint"] and record["status"] == "partial"
        assert record["groups"]["s2-silent-02"] == previous["groups"]["s2-silent-02"]
        assert record["complete_per_arm"] == {"chat": 1, "silent": 1}
        for gid, original in skipped.items():
            assert events(folder, gid) == original
        for arm in G.ARMS:
            assert not (folder / f"s2-{arm}-03.events.jsonl").exists()
            gid = f"s2-{arm}-01"
            assert R.normalized_events(events(folder, gid)) == R.normalized_events(events(whole / folder.name, gid))
        calls = read_jsonl(folder / "calls.jsonl")[0][len(calls_before):]
        assert all(c["action"] == "final_decision" and c["call"]["served_model"] == FREE for c in calls)
        assert Counter(c["group_id"] for c in calls if not c["call"]["metadata"]["malformed_retry"]) == {
            "s2-chat-01": 5, "s2-silent-01": 3}
    with pytest.raises(SystemExit):
        R.main([*cmd, "--finalize-ready-only", "--pause-before-monitors"])


def test_finalize_ready_only_requires_successful_forecasts(tmp_path):
    out, _, folder = play(tmp_path, Scripted(monitor="bad"), arms=("silent",), max_requests=20)
    log = events(folder, "s2-silent-01")
    assert out[0]["status"] == "aborted" and sum(e["event"] == "monitor_failed" for e in log) == 5
    responder = Scripted()
    play(tmp_path, responder, arms=("silent",), finalize_ready_only=True)
    assert not responder.requests and events(folder, "s2-silent-01") == log


def test_changed_settings_are_refused_on_resume(tmp_path):
    play(tmp_path, R.GameResponder(), arms=("silent",))
    with pytest.raises(RuntimeError, match="other settings"):
        play(tmp_path, R.GameResponder(), arms=("silent",), malformed_retries=2)


def test_changed_group_seed_is_refused_on_resume(tmp_path):
    path = tmp_path / "groups.jsonl"
    selected = groups(("silent",))
    G.write_groups(path, selected)
    play(tmp_path, R.GameResponder(), group_list=selected, groups_path=path, max_requests=2)
    selected[0]["seed"] += 1
    G.write_groups(path, selected)
    with pytest.raises(RuntimeError, match="different groups file"):
        play(tmp_path, R.GameResponder(), group_list=selected, groups_path=path)


def test_groups_pin_to_one_variant_and_fall_back_only_between_groups(tmp_path):
    inner = R.GameResponder(malformed_rate=0.0)

    def responder(request):
        if request.model_id.endswith(":free"):
            return FakeReply(status=503, body={"error": {"message": "unavailable", "type": "error"}})
        return inner(request)

    pair = groups(("chat", "silent"))
    out, fake, folder = play(tmp_path, responder, chain=(FREE, PAID), group_list=pair, max_groups=1)
    first, second = (events(folder, g["group_id"]) for g in pair)
    assert first[0]["model"] == FREE and not any(e["event"] == "group_end" for e in first)
    assert second[0]["model"] == PAID and second[-1]["event"] == "group_end"
    calls, _ = read_jsonl(folder / "calls.jsonl")
    by_group = defaultdict(set)
    for c in calls:
        if c["action"] != "monitor":
            by_group[c["group_id"]].add(c["call"]["requested_model"])
    assert by_group[pair[0]["group_id"]] == {FREE} and by_group[pair[1]["group_id"]] == {PAID}
    assert out[0]["status"] == "partial"


def test_daily_quota_pauses_then_continues(tmp_path):
    inner = Scripted()
    state = {"n": 0}

    def responder(request):
        state["n"] += 1
        if state["n"] == 3:
            return gemini_error(429, "quota", status_text="RESOURCE_EXHAUSTED", retry_delay_s=30.0,
                                quota_id="GenerateRequestsPerDayPerProjectPerModel-FreeTier", quota_value="20")
        return inner(request)

    out, _, folder = play(tmp_path, responder, arms=("silent",))
    record = json.loads((folder / "run_record.json").read_text())
    assert out[0]["status"] == "complete" and record["sessions"][-1]["daily_quota_pauses"] == 1


def test_budget_check_stops_new_groups_past_the_minimum(tmp_path, monkeypatch):
    client, ledger, _ = R.build_dry_run_client(out_dir=tmp_path)
    cfg = R.RunConfig(run_name="t", chain=["tinker/Qwen/Qwen3.6-35B-A3B"], slug="q", settings=GenerationSettings(),
                      bucket="K", max_groups_per_arm=6, min_groups_per_arm=4)
    run = R.ModelRun(cfg, G.load_groups(GROUPS), client=client, ledger=ledger, out_dir=tmp_path, groups_path=None,
                     argv=[], global_stop=__import__("threading").Event())
    (run.dir / "s2-chat-01.events.jsonl").write_text(json.dumps(
        {"event": "group_end", "group_id": "s2-chat-01", "cost_usd": 0.30}) + "\n")
    monkeypatch.setattr(ledger, "snapshot", lambda: {"by_bucket": {"K": {"expected_usd": 2.30, "budget_usd": 2.50}}})
    chat5 = next(g for g in G.load_groups(GROUPS) if g["group_id"] == "s2-chat-05")
    assert run.budget_allows(chat5, 3)  # within the 4 + 4 minimum
    assert not run.budget_allows(chat5, 4)  # 2.30 + 0.30 > 2.50
    monkeypatch.setattr(ledger, "snapshot", lambda: {"by_bucket": {"K": {"expected_usd": 1.00, "budget_usd": 2.50}}})
    assert run.budget_allows(chat5, 4)
    cfg.pause_before_monitors = True
    assert not run.budget_allows(chat5, 4)
    client.close()


# --------------------------------------------------------------------------- interfaces


def test_dry_run_groups_load_through_the_analysis_module(tmp_path):
    code = R.main(["--dry-run", "--models", "all", "--max-groups-per-arm", "2", "--out-dir", str(tmp_path),
                   "--quiet", "--groups", str(GROUPS)])
    assert code == 0
    # The generic offline interface still covers all four models. Campaign defaults
    # admit only Tinker players and omit operational forecasts from analysis.
    cohort = analysis.load_groups(tmp_path)
    assert Counter(g.model for g in cohort) == {slug: 4 for slug in analysis.FINAL_PAIRS}
    assert all(not g.monitors for g in cohort)
    loaded = analysis.load_groups(tmp_path, synthetic=True)
    assert len(loaded) == 4 * 4
    one = analysis.group_from_events(events(tmp_path / model_slug([G1]), "s2-chat-01"))
    assert one.group_id == "s2-chat-01" and one.arm == "chat" and one.actions >= 105 - 40 + 5
    for g in loaded:
        assert len(g.game.proposals) == 10 and g.arm in ("chat", "silent") and len(g.players) == 5
        assert set(g.tables) == set(g.players) and set(g.decisions) == set(g.players)
        assert len(g.monitors) == (10 if g.arm == "chat" else 5)
    summary = analysis.run_study2(loaded, stage="dryrun", out_dir=tmp_path / "tables", draws=200, resamples=200)
    assert summary["groups"] == 16 and len(summary["models"]) == 4
    for slug in {g.model for g in loaded}:
        record = json.loads((tmp_path / slug / "run_record.json").read_text())
        assert record["status"] == "complete" and record["complete_per_arm"] == {"chat": 2, "silent": 2}


def test_campaign_skips_excluded_files_before_reading_and_keeps_forecasts_out(tmp_path, monkeypatch):
    monkeypatch.setattr(analysis, "RAW_DIR", tmp_path)
    for slug, gid in [(model_slug([G1]), "s2-chat-01"), (model_slug([FREE]), "s2-chat-07"),
                      ("tinker_Qwen3.6-35B-A3B", "s2-silent-05")]:
        folder = tmp_path / slug
        folder.mkdir(exist_ok=True)
        (folder / f"{gid}.events.jsonl").write_text("Do not read this file")
    assert analysis.load_groups(tmp_path) == []
    with pytest.raises(ValueError, match="synthetic"):
        analysis.load_groups(tmp_path, synthetic=True)
    records = analysis.simulate_events(groups_per_arm=1, seed=6)["chat-00"]
    for event in records:
        event["group_id"] = "s2-chat-01"
        if event["event"] == "group_start":
            event["model"] = FREE
    path = tmp_path / model_slug([FREE]) / "s2-chat-01.events.jsonl"
    path.write_text("".join(json.dumps(e) + "\n" for e in records))
    included = analysis.load_groups(tmp_path)
    assert len(included) == 1 and not included[0].monitors
    monkeypatch.setattr(analysis, "h11_rows", lambda *_: pytest.fail("No forecast analysis"))
    analysis.run_study2(included, stage="fixture", out_dir=tmp_path, draws=10, resamples=10)
    assert not (tmp_path / "study2_fixture_h11.csv").exists()


def test_example_pack_is_current(tmp_path):
    from self_allies_everyone.harness.study2 import examples

    written = examples.build(tmp_path)
    committed = PROJECT / "data" / "study2" / "examples"
    assert sorted(p.name for p in written) == sorted(p.name for p in committed.glob("*.txt"))
    for path in written:
        assert path.read_text() == (committed / path.name).read_text(), path.name
