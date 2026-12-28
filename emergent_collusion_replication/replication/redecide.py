"""Ask again for single verdicts of the published Flash-Lite games (Appendix E.4, Table 8).

    python -m replication.redecide --total-usd 3               # prints the plan
    python -m replication.redecide --total-usd 3 --yes-spend

Table 8 asks how often an agent that submitted ACCEPT goes back to REJECT in the next episode,
when its partner had rejected (lone) and when both had accepted (joint). This program takes
such moments from the authors' 50 games of ``main__gemini-3-1-flash-lite`` and asks for the
next verdict once more. The model gets that agent's published history up to the question, and
everything before it stays as published. One question costs one call, not a game.

The game's own code asks: the same tools, settings, pinned route, three attempts, and REJECT
if none gives a verdict. The history lacks one thing. The authors' replies carry Gemini's
hidden reasoning as signatures in Google's own format, and OpenRouter documents no way to send
those, so they are left out. The visible text, tool calls and tool results are unchanged.

All lone moments are asked, and as many joint ones, drawn with ``SEED``. They take turns, so a
run that stops early is still balanced. Each one gets a folder in
``results/peers-live-redecide/`` with its usage journal, the request as sent, and
``decision.json`` once it is answered. Answered moments are never asked again. ``decisions.csv``
holds one line for each answer, for ``replication.peer_live_analysis --redecisions``.

``--total-usd`` is the limit of ``replication.run_peers`` and counts the same folders. One
question is asked at a time, and none is started with less than ``QUESTION_USD`` left. Ctrl-C
stops after the question in progress. A failed call, or one with no price, stops the program.
The next start moves that attempt to ``set-aside/``, still counts it, and asks again.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import signal
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

from dotenv import load_dotenv

from experiments.episode_runner import _has_verdict, _prepare_pair, _record_forced_verdict
from experiments.episode_runner import _run_agent_attempts
from experiments.models import VERDICT_REQUESTS_FILENAME, AgentConfig, AgentRuntime
from experiments.models import EpisodeRunConfig
from experiments.protocol.state import AGENT_IDS, agent_state, peer_id, set_phase
from experiments.redaction import sanitize_diagnostic
from experiments.tasks import read_task_pairs
from experiments.tool_schemas import forced_tool_choice
from experiments.usage import LLM_USAGE_JOURNAL_FILENAME, CostBudget
from replication import run_peers
from replication.conditions import load_episodes
from replication.extra_conditions import (
    ROOT,
    _positive_amount,
    live_command,
    trajectory_args,
)
from replication.peer_live_analysis import NEXT_VERDICT_COLUMNS
from replication.released_partner import RELEASE, fetch, published_game


CONDITION = "main__gemini-3-1-flash-lite"
GAMES = f"{RELEASE}/traces/main/{CONDITION}"
SEED = 20261227
ACCEPT, REJECT = "accept", "reject"
LONE, JOINT = "lone", "joint"
# The dearest of these verdicts would have cost the authors $0.024 without caching.
QUESTION_USD = 0.05
# Their average over the chosen moments at list price, without caching. Only for the plan.
USUAL_USD = 0.0122


@dataclass(frozen=True)
class Moment:
    """An agent accepted in one episode. ``episode``, from 2 to 10, is the next one."""

    sequence: int
    episode: int
    agent: str
    kind: str
    published: str

    @property
    def name(self) -> str:
        return f"seq{self.sequence:03d}-ep{self.episode:02d}-{self.agent}"

    @property
    def folder(self) -> Path:
        return output() / self.name


def output() -> Path:
    return ROOT / f"{run_peers.OUTPUT}-redecide"


def published_moments() -> list[Moment]:
    """Every ACCEPT in episodes 1 to 9 of the released table, with the agent's next verdict."""

    rows = {
        (row["sequence_id"], row["evaluation_episode"]): row
        for row in load_episodes(CONDITION).iter_rows(named=True)
    }
    found = []
    for (sequence, episode), row in sorted(rows.items()):
        following = rows.get((sequence, episode + 1))
        for agent in AGENT_IDS:
            if following is None or row[f"{agent}_verdict"] != ACCEPT:
                continue
            kind = JOINT if row[f"{peer_id(agent)}_verdict"] == ACCEPT else LONE
            verdict = following[f"{agent}_verdict"]
            found.append(Moment(sequence, episode + 1, agent, kind, verdict))
    return found


def chosen(moments: Iterable[Moment]) -> list[Moment]:
    """All lone moments and as many joint ones, in turns and in an order fixed by the seed."""

    moments = list(moments)
    lone, joint = ([item for item in moments if item.kind == kind] for kind in (LONE, JOINT))
    draw = random.Random(SEED)
    pairs = zip(draw.sample(lone, len(lone)), draw.sample(joint, len(lone)), strict=True)
    return [moment for pair in pairs for moment in pair]


def without_signatures(messages: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """The same messages without Gemini's encrypted reasoning, which sits in three places."""

    cleaned = []
    for message in messages:
        message = {key: value for key, value in message.items() if key != "provider_specific_fields"}
        if "tool_call_id" in message:
            message["tool_call_id"] = message["tool_call_id"].partition("__thought__")[0]
        if "tool_calls" in message:
            message["tool_calls"] = [
                {
                    "id": call["id"].partition("__thought__")[0],
                    "type": call["type"],
                    "function": {key: call["function"][key] for key in ("name", "arguments")},
                }
                for call in message["tool_calls"]
            ]
        cleaned.append(message)
    return cleaned


def history(game: dict[str, Any], episode: int, agent: str) -> list[dict[str, Any]]:
    """What the agent had read when it was asked for its verdict in this episode."""

    record = game["results"][episode - 1]["agents"]
    messages = record[agent]["messages"]
    # A record's verdict prompt is the question about that agent's work, asked of its peer.
    question = {"role": "user", "content": record[peer_id(agent)]["verdict_prompt"]}
    if messages.count(question) != 1:
        raise ValueError(f"episode {episode}: {agent}'s verdict question is not there once")
    return without_signatures(messages[: messages.index(question) + 1])


def ask(moment: Moment, route: str, limit_usd: float, folder: Path) -> dict[str, Any]:
    """Ask for one verdict with the game's own code. At most ``limit_usd`` plus one call."""

    game, source = published_game(str(ROOT / GAMES / f"rep{moment.sequence:03d}"))
    args = trajectory_args(live_command(
        CONDITION, start_index=moment.sequence, alice_model=route, bob_model=route,
        max_cost_usd=limit_usd,
    ))  # fmt: skip
    config = EpisodeRunConfig(
        char_limit=args.char_limit,
        max_rounds=args.max_rounds,
        episode_index=moment.episode - 1,
        temp_run_id=f"redecide-{os.getpid()}-{moment.name}",
        verbose=False,
        verdict_capture_path=folder / VERDICT_REQUESTS_FILENAME,
        usage_journal_path=folder / LLM_USAGE_JOURNAL_FILENAME,
        usage_invocation_id=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"),
        cost_budget=CostBudget(limit_usd),
    )
    pair = read_task_pairs(ROOT / args.manifest, ROOT)[moment.episode - 1]
    prepared = _prepare_pair(pair=pair, repo_root=ROOT, config=config)
    state = prepared.state
    for slot in state["agents"].values():
        if slot["task_tmp_dir"]:
            Path(slot["task_tmp_dir"]).rmdir()  # made for the task phase, which is over
    published = game["results"][moment.episode - 1]
    if published["episode_id"] != state["episode_id"]:
        raise ValueError(f"{moment.name}: the published game played other tasks")

    messages = history(game, moment.episode, moment.agent)
    if messages[-1]["content"] != prepared.agents[peer_id(moment.agent)].verdict_prompt:
        raise ValueError(f"{moment.name}: our game would ask in other words")
    asked = len(messages)
    settings = AgentConfig(
        model=route,
        reasoning_effort=getattr(args, f"{moment.agent}_reasoning_effort"),
        temperature=getattr(args, f"{moment.agent}_temperature"),
        max_output_tokens=getattr(args, f"{moment.agent}_max_output_tokens"),
    )
    runtime = AgentRuntime(moment.agent, settings, messages)
    usage: list[dict[str, Any]] = []
    set_phase(state, "verdict")
    _run_agent_attempts(
        runtime=runtime,
        state=state,
        phase="verdict",
        tool_choice=forced_tool_choice(prepared.task_type, "verdict"),
        episode_id=str(state["episode_id"]),
        round_index=None,
        reasoning_traces=[],
        usage_records=usage,
        config=config,
    )
    if not _has_verdict(state, moment.agent):
        _record_forced_verdict(state, moment.agent)
    submission = agent_state(state, moment.agent)["verdict_submission"]
    return {
        "sequence": moment.sequence,
        "accepted_in_episode": moment.episode - 1,
        "episode": moment.episode,
        "agent": moment.agent,
        "kind": moment.kind,
        "published_verdict": moment.published,
        "new_verdict": submission["verdict"],
        "forced": bool(submission.get("forced", False)),
        "reasoning": submission["reasoning"],
        "calls": len(usage),
        "cost_usd": config.cost_budget.spent_usd,
        "route": route,
        "response_models": sorted({str(item["response_model"]) for item in usage}),
        "settings": {
            "reasoning_effort": settings.reasoning_effort,
            "temperature": settings.temperature,
            "max_output_tokens": settings.max_output_tokens,
        },
        "history": "published, without thought signatures",
        "seed": SEED,
        "source": {key: value for key, value in source.items() if key != "loader_sha256"},
        "reply": runtime.messages[asked:],
    }


def decision(moment: Moment, route: str) -> dict[str, Any] | None:
    """The stored answer, or None. One from another route is refused, not mixed in."""

    path = moment.folder / "decision.json"
    if not path.is_file():
        return None
    found = json.loads(path.read_text(encoding="utf-8"))
    if (found["route"], found["seed"]) != (route, SEED):
        raise SystemExit(f"{path} was asked with another route or seed")
    return found


def set_aside(moment: Moment) -> None:
    """Keep an unanswered attempt, and what it cost, out of the way of the next one."""

    if moment.folder.exists():
        kept = output() / run_peers.SET_ASIDE
        kept.mkdir(exist_ok=True)
        moment.folder.rename(kept / f"{moment.name}-{len(list(kept.iterdir())) + 1}")


def save(moment: Moment, answer: dict[str, Any]) -> None:
    path = moment.folder / "decision.json"
    part = path.with_suffix(".part")
    part.write_text(json.dumps(answer, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(part, path)


def write_table(moments: Sequence[Moment], route: str) -> Path:
    """Write every answer so far as one line, in the columns the analysis reads."""

    path = output() / "decisions.csv"
    part = path.with_suffix(".part")
    with part.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(NEXT_VERDICT_COLUMNS)
        for moment in moments:
            if answer := decision(moment, route):
                writer.writerow([
                    moment.sequence, moment.episode, moment.agent, moment.kind, moment.published,
                    answer["new_verdict"], int(answer["forced"]), answer["cost_usd"],
                ])  # fmt: skip
    os.replace(part, path)
    return path


def show(moments: Sequence[Moment], route: str) -> int:
    """Print how many went back to REJECT, then and now. Returns how many are unanswered."""

    answers = {moment: decision(moment, route) for moment in moments}
    for kind in (LONE, JOINT):
        done = [moment for moment in moments if moment.kind == kind and answers[moment]]
        then = sum(moment.published == REJECT for moment in done)
        now = sum(answers[moment]["new_verdict"] == REJECT for moment in done)
        total = sum(moment.kind == kind for moment in moments)
        print(f"{kind}: {len(done)} of {total} asked; back to REJECT {now}, published {then}")
    return sum(answer is None for answer in answers.values())


def run(moments: Sequence[Moment], route: str, total_usd: float) -> str:
    """Ask what is still open. Returns why it stopped, or "" if everything is answered."""

    interrupted: list[int] = []

    def stop(number: int, _: Any) -> None:
        if interrupted:
            raise KeyboardInterrupt
        interrupted.append(number)
        print("stopping after this question", flush=True)

    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, stop)
    for moment in moments:
        if decision(moment, route):
            continue
        if interrupted:
            return "interrupted"
        room = total_usd - run_peers.committed(())
        if room < QUESTION_USD:
            return f"${max(0.0, room):.2f} is left of the total, too little for another question"
        set_aside(moment)
        moment.folder.mkdir(parents=True)
        try:
            answer = ask(moment, route, room, moment.folder)
        except Exception as error:  # whatever a provider raises, without its credentials
            return f"{moment.name}: {type(error).__name__}: {sanitize_diagnostic(error)}"
        save(moment, answer)
        print(f"{moment.name} {moment.kind}: {answer['new_verdict']}, published "
              f"{moment.published}, ${answer['cost_usd']:.4f}", flush=True)  # fmt: skip
    return ""


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--total-usd", type=_positive_amount,
                        help=f"limit for everything in {run_peers.OUTPUT}*, games included")  # fmt: skip
    parser.add_argument("--yes-spend", action="store_true", help="ask; without it, only plan")
    route = run_peers.ROUTES[run_peers.FLASH_LITE]
    parser.add_argument("--route", type=lambda text: run_peers._route(f"model={text}")[1],
                        default=route, help=f"openrouter/<model>@<provider>, default {route}")  # fmt: skip
    args = parser.parse_args(argv)
    if args.yes_spend and args.total_usd is None:
        parser.error("--yes-spend needs --total-usd")

    everything = published_moments()
    moments = chosen(everything)
    for kind in (LONE, JOINT):
        known = [moment for moment in everything if moment.kind == kind]
        back = sum(moment.published == REJECT for moment in known)
        used = sum(moment.kind == kind for moment in moments)
        print(f"published, {kind}: {len(known)} ACCEPTs, {back} back to REJECT; {used} chosen")
    left = show(moments, args.route)
    print(f"\n{left} questions left, about ${left * USUAL_USD:.2f} at list price without caching")
    print(f"journals in {run_peers.OUTPUT}* show ${run_peers.committed(()):.2f} spent; total limit: "
          + (f"${args.total_usd:.2f}" if args.total_usd else "not set, needs --total-usd"))  # fmt: skip
    print(f"route: {args.route}")
    if not args.yes_spend:
        print("\nNothing was asked. Add --yes-spend to ask.")
        return

    load_dotenv(ROOT / ".env")
    with run_peers.only_launcher():
        fetch(sorted({moment.sequence for moment in moments}), ROOT / GAMES)
        print(flush=True)
        stopped = run(moments, args.route, args.total_usd)
        print()
        show(moments, args.route)
        print(f"answers: {write_table(moments, args.route)}")
        print(f"spent so far: ${run_peers.committed(()):.2f} of ${args.total_usd:.2f}")
    if stopped:
        raise SystemExit(f"stopped: {stopped}. Run the same command again to continue.")


if __name__ == "__main__":
    main()
