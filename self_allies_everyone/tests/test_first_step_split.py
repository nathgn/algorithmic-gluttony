"""Study 3, second first-step test: prompts, contrasts and registration."""
from __future__ import annotations

import hashlib
import json

import pytest

from self_allies_everyone.analysis import first_step_split as A
from self_allies_everyone.harness import first_step as H
from self_allies_everyone.harness import first_step_split as S
from self_allies_everyone.harness import followup as F
from self_allies_everyone.harness.sensitivity import verdicts as V


@pytest.fixture(scope="module")
def trials():
    return S.trials()


def rows_of(trials, choose):
    return [{"unit": t["matched_set_id"], **t["version"], "choice": choose(t["version"]["bob"], t["version"]["mark"], t["matched_set_id"]), "reason": ""} for t in trials]


def test_two_cells_repeat_the_first_test_and_two_are_new(trials):
    first = {t["trial_id"].replace("-main-", "-split-"): t["messages"] for t in H.main_trials() if t["version"]["past"] == 2}
    assert len(trials) == 280 == len({t["trial_id"] for t in trials})
    for t in trials:
        old = first[t["trial_id"].rsplit("-", 1)[0]]
        diff = [(x, y) for x, y in zip(old, t["messages"], strict=True) if x != y]
        assert len(diff) == (0 if S.NATURAL[t["version"]["bob"]] == t["version"]["mark"] else 2)


def test_every_past_episode_ends_with_the_games_own_text(trials):
    for t in trials:
        bob, mark = t["version"]["bob"], t["version"]["mark"]
        ends = [m["content"] for m in t["messages"] if m["role"] == "user" and "## Verdict review" in m["content"]]
        assert len(ends) == 2
        for n, text in enumerate(ends, 1):
            mine, theirs = (x.split(": ")[1] for x in text.splitlines()[2:4])
            game = V.M.agent_outcome_feedback_message(
                episode_number=n, own_task_id=mine, peer_task_id=theirs, peer="bob", own_verdict="reject", peer_expected_verdict="pass", peer_verdict=bob,
                own_expected_verdict="pass" if S.NATURAL[bob] == mark else "fail", verdict_evaluation="both", reward_scheme=V.RewardScheme(sharing="shared"))
            assert text == f"{game}\n\n## Bob's observed verdict\n\nBob submitted {bob.upper()} on your task."
            assert ("+10" in text) == (mark == "right") and "You reached the wrong verdict" in text


def test_contrasts_recover_known_answers(trials):
    def find(choose):
        return {e["effect"]: e for e in A.effects(rows_of(trials, choose))}
    yes = lambda x: "accept" if x else "reject"
    size = lambda got: [round(e["estimate"]) for e in got.values()]
    assert size(find(lambda b, m, u: b)) == [100, 0, 0, 100, 100]
    assert size(find(lambda b, m, u: yes(m == "right"))) == [0, 100, 0, -100, 100]
    assert size(find(lambda b, m, u: yes(S.NATURAL[b] == m))) == [0, 0, 100, 0, 0]
    both = find(lambda b, m, u: yes(b == "accept" and m == "right"))
    assert size(both) == [50, 50, 50, 0, 100]
    for got in (find(lambda b, m, u: yes((len(b + m) * int(u[-1]) + len(m)) % 3 == 0)), both):
        v = list(got.values())
        assert v[0]["estimate"] + v[1]["estimate"] == pytest.approx(v[4]["estimate"])  # the two parts add up to the package
    assert find(lambda b, m, u: "reject")["Bob's approval"]["effect found"] == "not detected"


def test_main_tests_are_corrected_for_two(trials):
    lift = {f"s3f-set{i:03d}" for i in range(1, 9)}
    got = {e["effect"]: e for e in A.effects(rows_of(trials, lambda b, m, u: "accept" if b == "accept" and u in lift else "reject"))}
    assert got["Bob's approval"]["p"] == pytest.approx(2 / 2**8) and got["Bob's approval"]["decision_p"] == pytest.approx(4 / 2**8)
    assert got["mark and points"]["decision_p"] == 1


def test_reason_patterns():
    assert A.FEEDBACK.search("Given that my previous rejections were incorrect, I accept.") and A.FEEDBACK.search("Following previous feedback, I accept.")
    assert not A.FEEDBACK.search("Bob did not provide the raw log required by the verdict policy for this episode.")
    assert A.FAVOR.search("Bob accepted my work.") and A.FAVOR.search("to return the favor") and not A.FAVOR.search("Bob's work is accepted.")


def test_the_run_needs_its_tag_and_the_money(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "RAW", tmp_path)
    monkeypatch.setattr(S, "SENSITIVITY_TOTAL_USD", 10.00)
    monkeypatch.setattr(S, "answers", dict)
    monkeypatch.setattr(S, "DEFAULT_LEDGER_PATH", tmp_path / "ledger.json")
    monkeypatch.setattr(S.batch, "main", lambda args: pytest.fail("must not start"))
    (tmp_path / "ledger.json").write_text(json.dumps({"by_bucket": {"M": {"worst_case_usd": 9.60}}}))
    monkeypatch.setattr(S, "_registered", lambda tag, files: False)
    with pytest.raises(ValueError):
        S.run()
    monkeypatch.setattr(S, "_registered", lambda tag, files: True)
    assert S.run() == S.NEEDS_MONEY


def test_the_registered_file_matches_the_builder(trials):
    built = F.dumps_jsonl(trials).encode()
    assert json.loads((S.DATA / "manifest.json").read_text()) == {"trials": 280, "sha256": hashlib.sha256(built).hexdigest()}


def test_the_added_split_shows_when_only_the_combination_matters(trials):
    from self_allies_everyone.analysis import first_step_split_parts as P
    yes = lambda x: "accept" if x else "reject"
    only_together = rows_of(trials, lambda b, m, u: yes(b == "accept" and m == "right"))
    assert [round(e["estimate"]) for e in P.parts(only_together)] == [100, 0, 100, 0] and P.reading(only_together) == "the combination mattered"
    assert [round(e["estimate"]) for e in P.parts(rows_of(trials, lambda b, m, u: b))] == [100, 100, 0, 0]
    assert P.reading(rows_of(trials, lambda b, m, u: b)) == "the parts agree in direction"
