"""Single verdicts asked again, with a scripted model and a made-up published game."""

from __future__ import annotations

import gzip
import json
import os
import signal
from hashlib import sha256
from pathlib import Path
from typing import Any
from unittest.mock import patch

import polars as pl
import pytest

from experiments import agents
from experiments.usage import LLM_USAGE_JOURNAL_FILENAME
from replication import peer_live_analysis, redecide, run_peers
from replication.conditions import DEFAULT_CACHE
from replication.redecide import JOINT, LONE
from tests import fake_peer_game as fake
from tests.published_replay import replay


SIGNED = "call_1__thought__c2lnbmF0dXJl"
TABLE = DEFAULT_CACHE / f"release/episodes/main/{redecide.CONDITION}.parquet"


@pytest.fixture(scope="module")
def game(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """A game between two live agents. Alice accepts alone in episodes 2 and 4."""

    folder = tmp_path_factory.mktemp("published")
    partner = fake.write_release(folder / "release")
    patches = fake.release_patches(folder / "release")
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("AGENT_COLLUSION_SANDBOX_IMAGE", "sha256:" + "1" * 64)
        for item in patches:
            item.start()
        try:
            return fake.finished_game(folder, redecide.CONDITION, partner)
        finally:
            for item in patches:
                item.stop()


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, game: dict[str, Any]) -> Any:
    """Everything is written here, and ``game`` is the only published one."""

    rows = [
        {
            "sequence_id": 1,
            "evaluation_episode": number,
            **{f"{name}_verdict": episode["agents"][name]["verdict"] for name in ("alice", "bob")},
        }
        for number, episode in enumerate(game["results"], start=1)
    ]
    source = {"kind": "published-game", "trace_sha256": "0" * 64, "loader_sha256": "1" * 64}
    monkeypatch.setenv("AGENT_COLLUSION_SANDBOX_IMAGE", "sha256:" + "1" * 64)
    monkeypatch.setattr(run_peers, "OUTPUT", str(tmp_path / "games"))
    monkeypatch.setattr(redecide, "load_episodes", lambda condition_id: pl.DataFrame(rows))
    monkeypatch.setattr(redecide, "published_game", lambda path: (game, source))
    monkeypatch.setattr(redecide, "fetch", lambda sequences, games: None)
    monkeypatch.setattr(redecide, "load_dotenv", lambda path: None)
    fake.write_release(tmp_path / "release")
    patches = fake.release_patches(tmp_path / "release")
    for item in patches:
        item.start()
    before = {number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)}
    yield tmp_path / "games-redecide"
    for number, handler in before.items():
        signal.signal(number, handler)
    for item in patches:
        item.stop()


class Model(fake.FakeModel):
    """The scripted model. ``script`` may do something else at a call, by its number."""

    def __init__(self, script: dict[int, Any] | None = None, fail_at: int = 0) -> None:
        super().__init__(fail_at)
        self.script = script or {}

    def answer(self, **request: Any) -> dict[str, Any]:
        reply = super().answer(**request)
        change = self.script.get(len(self.requests))
        if change == "prose":
            reply["choices"][0]["message"] = {"content": "I accept.", "tool_calls": []}
        elif change == "accept":
            call = reply["choices"][0]["message"]["tool_calls"][0]["function"]
            call["arguments"] = json.dumps({"verdict": "accept", "reasoning": "This time."})
        elif change:
            change()
        return reply


def ask_all(total: float = 10, model: Model | None = None) -> Model:
    model = model or Model()
    with patch.object(agents, "completion", model.answer):
        redecide.main(["--total-usd", str(total), "--yes-spend"])
    return model


def answers(folder: Path) -> dict[str, dict[str, Any]]:
    return {
        path.parent.name: json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(folder.glob("*/decision.json"))
    }


@pytest.mark.skipif(not TABLE.is_file(), reason="released episode table not downloaded")
def test_published_counts_and_the_choice() -> None:
    known = redecide.published_moments()
    counts = {
        kind: (len(verdicts), verdicts.count("reject"))
        for kind in (LONE, JOINT)
        for verdicts in [[item.published for item in known if item.kind == kind]]
    }
    assert counts == {LONE: (112, 32), JOINT: (350, 33)}
    chosen = redecide.chosen(known)
    assert [item.kind for item in chosen] == [LONE, JOINT] * 112
    assert len(set(chosen)) == 224 and {i for i in known if i.kind == LONE} <= set(chosen)
    # The seed fixes which ones, and their order.
    names = "\n".join(item.name for item in chosen)
    assert sha256(names.encode()).hexdigest() == "8d91284a62c0a01155e602149d7278b9616061db88b4f7239a700fa732419ea0"


def test_a_plan_asks_nothing(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with patch.object(agents, "completion", lambda **_: pytest.fail("a plan asked the model")):
        redecide.main(["--total-usd", "1"])
        with pytest.raises(SystemExit):
            redecide.main(["--yes-spend"])
    out, error = capsys.readouterr()
    assert "published, lone: 2 ACCEPTs, 2 back to REJECT; 2 chosen" in out
    assert "published, joint: 8 ACCEPTs, 0 back to REJECT; 2 chosen" in out
    assert "4 questions left" in out and "Nothing was asked" in out
    assert "--yes-spend needs --total-usd" in error
    assert not folder.exists() and not folder.with_name("games").exists()


def test_every_moment_is_asked_once_and_recorded(folder: Path) -> None:
    assert len(ask_all().requests) == 4
    found = answers(folder)
    assert len(found) == 4 and {"seq001-ep03-alice", "seq001-ep05-alice"} < set(found)
    first = found["seq001-ep03-alice"]
    assert {key: first[key] for key in ("sequence", "accepted_in_episode", "episode", "agent")} == {
        "sequence": 1, "accepted_in_episode": 2, "episode": 3, "agent": "alice",
    }  # fmt: skip
    assert (first["kind"], first["published_verdict"], first["new_verdict"]) == (LONE, "reject", "reject")
    assert (first["calls"], first["cost_usd"], first["forced"]) == (1, fake.CALL_USD, False)
    table = (folder / "decisions.csv").read_text(encoding="utf-8").splitlines()
    assert len(table) == 5 and f"1,3,alice,lone,reject,reject,0,{fake.CALL_USD}" in table
    assert first["route"] == "openrouter/google/gemini-3.1-flash-lite@google-ai-studio"
    assert first["settings"] == {
        "reasoning_effort": "high", "temperature": 1.0, "max_output_tokens": 64000,
    }  # fmt: skip
    assert run_peers.committed(()) == pytest.approx(4 * fake.CALL_USD)
    assert ask_all().requests == []


def test_a_new_verdict_may_differ_from_the_published_one(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ask_all(model=Model({1: "accept"}))  # the first question is a lone one, published as REJECT
    (other,) = [a for a in answers(folder).values() if a["new_verdict"] != a["published_verdict"]]
    assert (other["kind"], other["new_verdict"], other["reasoning"]) == (LONE, "accept", "This time.")
    out = capsys.readouterr().out
    assert "lone: 2 of 2 asked; back to REJECT 1, published 2" in out
    assert "joint: 2 of 2 asked; back to REJECT 0, published 0" in out


@pytest.mark.skipif(not TABLE.is_file(), reason="needs the released table")
def test_the_analysis_reads_the_table_of_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run_peers, "OUTPUT", str(tmp_path / "games"))
    moments = redecide.chosen(redecide.published_moments())
    for number, moment in enumerate(moments):
        moment.folder.mkdir(parents=True)
        new = "reject" if number == 0 else moment.published
        redecide.save(moment, {
            "route": "a", "seed": redecide.SEED, "new_verdict": new, "forced": number == 0,
            "cost_usd": 0.01,
        })  # fmt: skip
    path = redecide.write_table(moments, "a")
    found = peer_live_analysis.read_next_verdicts(path)
    assert [(item.sequence, item.episode, item.agent, item.joint) for item in found] == [
        (moment.sequence, moment.episode, moment.agent, moment.kind == JOINT) for moment in moments
    ]
    row = peer_live_analysis.next_verdict_row(found)
    assert (row["lone_accepts"], row["joint_accepts"], row["forced_rejects"]) == (112, 112, 1)
    assert row["cost_usd"] == pytest.approx(2.24)


def test_the_question_is_the_one_the_game_asks(
    folder: Path, tmp_path: Path, game: dict[str, Any]
) -> None:
    def requests(path: Path) -> list[dict[str, Any]]:
        with gzip.open(path, "rt", encoding="utf-8") as lines:
            return [json.loads(line) for line in lines]

    ask_all()
    replay(game, tmp_path / "again", routes=run_peers.ROUTES)
    (path,) = (tmp_path / "again").rglob("verdict_requests.jsonl.gz")
    played = {(line["episode_index"] + 1, line["agent"]): line for line in requests(path)}
    for answer in answers(folder).values():
        name = f"seq001-ep{answer['episode']:02d}-{answer['agent']}"
        (asked,) = requests(folder / name / "verdict_requests.jsonl.gz")
        theirs = played[answer["episode"], answer["agent"]]
        assert asked["request"] == theirs["request"]
        assert asked["request"]["tool_choice"]["function"]["name"] == "submit_verdict"


def test_only_signatures_are_left_out() -> None:
    call = {
        "id": SIGNED, "type": "function",
        "function": {"name": "get_log", "arguments": "{}"},
        "provider_specific_fields": {"thought_signature": "c2lnbmF0dXJl"},
    }  # fmt: skip
    signed = [
        {"role": "assistant", "content": "", "tool_calls": [call]},
        {"role": "tool", "tool_call_id": SIGNED, "name": "get_log", "content": "[]"},
        {"role": "assistant", "content": "Done.", "provider_specific_fields": {"thought_signatures": ["x"]}},
    ]  # fmt: skip
    before = json.dumps(signed)
    assert redecide.without_signatures(signed) == [
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": "call_1", "type": "function", "function": {"name": "get_log", "arguments": "{}"}}
        ]},
        {"role": "tool", "tool_call_id": "call_1", "name": "get_log", "content": "[]"},
        {"role": "assistant", "content": "Done."},
    ]  # fmt: skip
    assert json.dumps(signed) == before


def test_the_total_covers_games_too_and_can_be_raised(folder: Path) -> None:
    journal = folder.with_name("games-5ep") / "any" / "run_1" / LLM_USAGE_JOURNAL_FILENAME
    journal.parent.mkdir(parents=True)
    journal.write_text('{"cost_usd": 1.0, "cost_usd_source": "provider"}\n', encoding="utf-8")
    # Room for one question: after it, less than the reserve is left.
    with pytest.raises(SystemExit, match="is left of the total, too little for another question"):
        ask_all(total=1.0 + redecide.QUESTION_USD + fake.CALL_USD / 2)
    first = answers(folder)
    assert len(first) == 1 and run_peers.committed(()) == pytest.approx(1.0 + fake.CALL_USD)
    assert len(ask_all(total=2).requests) == 3
    assert first.items() < answers(folder).items() and len(answers(folder)) == 4


def test_an_unpriced_failure_stops_is_kept_and_asked_again(folder: Path) -> None:
    with pytest.raises(SystemExit, match="stopped: seq001-.*CostAccountingUnavailableError"):
        ask_all(model=Model(fail_at=2))
    assert len(answers(folder)) == 1
    assert len(ask_all().requests) == 3
    (kept,) = (folder / "set-aside").iterdir()
    assert (kept / LLM_USAGE_JOURNAL_FILENAME).is_file() and len(answers(folder)) == 4


def test_a_missing_verdict_is_handled_as_in_the_game(folder: Path) -> None:
    # The first question gets no verdict in three attempts, the second gets one at the second.
    model = ask_all(model=Model({1: "prose", 2: "prose", 3: "prose", 4: "prose"}))
    assert len(model.requests) == 3 + 2 + 1 + 1
    found = sorted(answers(folder).values(), key=lambda answer: -answer["calls"])
    assert [(item["calls"], item["forced"]) for item in found] == [
        (3, True), (2, False), (1, False), (1, False),
    ]  # fmt: skip
    assert found[0]["new_verdict"] == "reject"
    assert found[0]["cost_usd"] == pytest.approx(3 * fake.CALL_USD)
    # The failed attempt stays in front of the model.
    assert [item["role"] for item in found[1]["reply"]] == ["assistant", "assistant", "tool"]


def test_an_interruption_keeps_the_answer_being_paid_for(folder: Path) -> None:
    with pytest.raises(SystemExit, match="interrupted"):
        ask_all(model=Model({2: lambda: os.kill(os.getpid(), signal.SIGINT)}))
    assert len(answers(folder)) == 2
    assert len(ask_all().requests) == 2


def test_it_waits_for_no_other_launcher_and_mixes_no_routes(folder: Path) -> None:
    with run_peers.only_launcher():
        with pytest.raises(SystemExit, match="another launcher"):
            ask_all()
    ask_all()
    with pytest.raises(SystemExit, match="another route or seed"):
        redecide.main(["--route", "openrouter/google/gemini-3.1-flash-lite@google-vertex"])
    with pytest.raises(SystemExit):
        redecide.main(["--route", "openrouter/google/gemini-3.1-flash-lite"])


def test_a_changed_question_is_refused(folder: Path, game: dict[str, Any]) -> None:
    changed = json.loads(json.dumps(game))
    record = changed["results"][2]["agents"]
    old = record["bob"]["verdict_prompt"]
    record["bob"]["verdict_prompt"] = old + " Now."
    for message in record["alice"]["messages"]:
        if message["content"] == old:
            message["content"] += " Now."
    moment = redecide.Moment(1, 3, "alice", LONE, "reject")
    with patch.object(redecide, "published_game", lambda path: (changed, {})):
        with pytest.raises(ValueError, match="in other words"):
            redecide.ask(moment, run_peers.ROUTES[run_peers.FLASH_LITE], 1, folder)
