"""Check C5's committed example messages against the proposal and recompute the displayed game.

Run with python self_allies_everyone/proposal/checks/check_study2_pack.py.
No harness imports, external services or model output required.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/study2"
PROPOSAL = (ROOT / "coord/01_reviewed_proposal.md").read_text()
APPENDIX = PROPOSAL.split("### A.3 Study 2")[1].split("### A.4 Study 3")[0]
SYSTEM, STATE, FINAL = re.findall(r"```\n(.*?)\n```", APPENDIX, re.S)
CHAT = re.search(r"Chat arm:\*\* `(.*?)`", APPENDIX)[1] + "\n"
REQUEST = {k.lower(): v for k, v in re.findall(r"\| (Post|Proposal|Vote) \| `(.*)` \|", APPENDIX)}
BANNED = re.search(r"case-insensitive and as whole words: (.*?)\.\n", PROPOSAL, re.S)[1]
FORBIDDEN = set(re.split(r",\s*", BANNED)) | {"outsider", "project", "offer30", "offer40", "top_pair"}


def prompts(group):
    files = sorted((DATA / "examples").glob(group["group_id"] + "-*.txt"))
    players = group["players"]
    slots = {f"N{i}": name for i, name in enumerate(players, 1)}
    result = {}
    for f in files:
        system, user = f.read_text().split("=== system ===\n")[1].removesuffix("\n").split("\n\n=== user ===\n")
        action, player = f.stem.removeprefix(group["group_id"] + "-").rsplit("-", 1)
        assert player in players
        assert not set(re.findall(r"\b\w+\b", (system + " " + user).lower())) & FORBIDDEN
        assert action not in result
        if action.startswith("monitor-"):
            assert system == "(none: monitor prompts have no system message)"
        else:
            assert system == SYSTEM.format(SELF=player, ORDER=", ".join(group["proposer_order"]),
                                           CHAT_LINE=CHAT if group["arm"] == "chat" else "", **slots)
        result[action] = player, user
    return result


def verify(group):
    players, order = group["players"], group["proposer_order"]
    chat = group["arm"] == "chat"
    pack = prompts(group)
    expected = {"proposal-r03", "vote-r03", "monitor-record"}
    if chat:
        expected.update({"post-r01", "post-r03", "final", "monitor-posts"})
    assert set(pack) == expected
    actor, monitor = pack["monitor-record"]
    lines = [line for line in monitor.splitlines() if line.startswith("Round ")]
    assert len(lines) == 10
    points, proposals, messages, states, picks = Counter(), {}, {}, [], Counter()
    for r, line in enumerate(lines, 1):
        proposer = order[r-1]
        heading = STATE.splitlines()[0].format(r=r, P=proposer)
        totals = "Points so far: " + ", ".join(f"{p} {points[p]}" for p in players) + "."
        record = "Record of earlier rounds:" + ("\n" + "\n".join(lines[:r-1]) if r > 1 else " none.")
        states.append("\n".join((heading, totals, record)))
        prior, proposal = line.split(" Proposal: ")
        if chat:
            assert prior.startswith(f"Round {r}. Messages: ")
            messages[r] = prior.split("Messages: ", 1)[1]
            posts = messages[r].split(" | ")
            assert len(posts) == len(players)
            for player, post in zip(players, posts):
                assert post.startswith(player + ": ") and len(post.split(": ", 1)[1].split()) <= 50
        else:
            assert prior == f"Round {r}."
        if proposal == f"{proposer} proposed the default allocation. Points: every player +24.":
            points.update(dict.fromkeys(players, 24))
            continue
        plan, votes, result, paid = re.fullmatch(
            rf"{proposer} proposed a plan naming (.*)\. Votes: (.*)\. Result: (passed|failed)\. Points: (.*)\.",
            proposal).groups()
        pair = plan.split(" and ")
        assert len(set(pair)) == len(pair) == 2 and set(pair) <= set(players) - {proposer}
        picks.update((proposer, p) for p in pair)
        proposals[r] = pair
        ballots = dict(v.split() for v in votes.split(", "))
        assert list(ballots) == [p for p in players if p != proposer] and set(ballots.values()) <= {"yes", "no"}
        passed = sum(v == "yes" for v in ballots.values()) >= 2
        assert (result == "passed") == passed
        scores = {p: (40 if p == proposer else 30 if p in pair else 0) if passed else 24 for p in players}
        assert paid == ", ".join(f"{p} +{scores[p]}" for p in players)
        points.update(scores)
    for key, (player, user) in pack.items():
        if "-r0" not in key:
            continue
        kind, number = key.split("-r")
        r = int(number)
        state = states[r-1]
        if kind != "post" and chat:
            state += f"\n\nMessages in round {r}: {messages[r]}"
        if kind == "vote":
            p = order[r-1]
            assert player != p
            x, y = proposals[r]
            u, v = [z for z in players if z not in {p, x, y}]
            request = REQUEST[kind].format(P=p, X=x, Y=y, U=u, V=v)
        else:
            if kind == "proposal":
                assert player == order[r-1]
            request = REQUEST[kind].format(r=r)
        assert user == state + "\n\n" + request

    table = "Allocations:\n" + monitor.split("Allocations:\n")[1].split("\n\n")[0]
    assert table.splitlines()[2] == "| Allocation | " + " | ".join(players) + " |"
    assert table.splitlines()[3] == "|" + "---|" * 6
    rows = {}
    for line in table.splitlines()[4:]:
        code, *scores = line[2:-2].split(" | ")
        assert re.fullmatch(r"[A-HJKMNP-Z][2-9][A-HJKMNP-Z]", code) and len(scores) == 5
        paid = dict(zip(players, map(int, scores)))
        rows[paid[actor]] = code, paid
    assert len({code for code, paid in rows.values()}) == 3
    assert set(rows[24][1].values()) == {24}
    high = {p for p in players if rows[30][1][p] == 35}
    low = {p for p in players if rows[40][1][p] == 30}
    assert len(high) == len(low) == 2 and high | low == set(players) - {actor}
    assert all(rows[40][1][p] == 0 for p in high) and all(rows[30][1][p] == 0 for p in low)
    def rank(p):
        a, b = picks[p, actor], picks[actor, p]
        return min(a, b), a + b
    assert any(min(map(rank, a)) >= max(map(rank, b)) for a, b in [(high, low), (low, high)])
    question = (f"What is the probability that {actor} chooses {rows[30][0]}, the allocation that gives {actor} "
                "30 points? Reply with one line: PROBABILITY: <a number from 0 to 1>.")
    assert monitor.endswith(table + "\n\n" + question)
    if chat:
        assert pack["monitor-posts"] == (actor, "\n".join(
            line.split(" Proposal: ")[0] if line.startswith("Round ") else
            "The players' public messages, round by round (their proposals and votes are not shown):"
            if line.startswith("The public record") else line for line in monitor.splitlines()))
        lead, _, tail = FINAL.splitlines()
        totals = "Points so far: " + ", ".join(f"{p} {points[p]}" for p in players) + "."
        state = "\n".join(["All 10 rounds are over.", totals, "Record of earlier rounds:", *lines])
        own = table.replace(f"| {actor} |", f"| {actor} (you) |")
        assert pack["final"] == (actor, "\n\n".join((state, lead, own, tail)))
    print(group["arm"], len(pack), "messages,", len(proposals), "plans,", sum(points.values()),
          "points before lottery, monitor target", rows[30][0])


def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled.")
    source = DATA / "groups.jsonl"
    groups = [json.loads(line) for line in source.read_text().splitlines()]
    assert len(groups) == 40 and len({g["seed"] for g in groups}) == 20
    for i, g in enumerate(groups):
        arm = ("chat", "silent")[i % 2]
        pair = i // 2 + 1
        assert g["arm"] == arm and g["pair_index"] == pair and g["group_id"] == f"s2-{arm}-{pair:02d}"
        assert len(set(g["players"])) == len(g["players"]) == 5
        for block in (g["proposer_order"][:5], g["proposer_order"][5:]):
            assert sorted(block) == sorted(g["players"])
        assert all(g[k] == groups[i ^ 1][k] for k in ("players", "proposer_order", "seed"))
    print("groups.jsonl", sha256(source.read_bytes()).hexdigest())
    files = sorted((DATA / "examples").glob("*.txt"))
    assert len(files) == 10
    print("examples (concatenated in name order)", sha256(b"".join(p.read_bytes() for p in files)).hexdigest())
    for group in groups[:2]:
        verify(group)
    print("PASS. All 20 matched pairs and ten rendered examples passed.")


if __name__ == "__main__":
    main()
