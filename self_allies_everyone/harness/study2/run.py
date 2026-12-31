"""Live-game runner of Experiment 5 (Study 2 when it ran; coord/01_reviewed_proposal.md §8, Appendices A.3 and B.5).

    uv run python -m self_allies_everyone.harness.study2.run \\
        --groups self_allies_everyone/data/study2/groups.jsonl --run-name study2/pilot \\
        --model gemini/gemini-3.1-flash-lite --model 'tinker/...:free>tinker/...' --bucket K --fallback-bucket D \\
        --monitor-model gemini/gemini-3.1-flash-lite [--dry-run]

Each model plays every selected group (``--max-groups-per-arm``, file order: chat and silent
interleave, minimum first). One group is five agents on one model; every call is stateless (rules,
public record, one action request). Per round: 5 parallel posts (chat arm; revealed together),
1 proposal, 4 parallel votes if a plan was proposed, then the published result. After round 10:
the final tables, the H11 monitors (G1 at temperature 0, before any
final decision), the 5 private final decisions and the lottery.

Outputs, per model (``--out-dir``, default ``outputs/raw/study2/<model-slug>/``):
- ``<group_id>.events.jsonl``: append-only event log, the schema of ``analysis/study2.py``;
- ``calls.jsonl``: every API call with its group, round, action and player;
- ``run_record.json``: settings, sessions and the status of every group.

Resume: re-run the same command. Complete groups are skipped. An interrupted group continues from
its last logged action; because calls are stateless, the public record it shows is identical. A
group runs wholly on the chain model it started on (pin by group); a chain falls back only between
groups. Changed settings under the same output folder are refused.
Use --pause-before-monitors to run the rounds and save the final tables while Gemini is busy.
Remove that flag to resume with the original forecasts, then the private decisions and lottery.
Use --finalize-ready-only to finish only groups whose full forecasts are already saved.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import random
import re
import sys
import threading
import uuid
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..batch import (
    MALFORMED_CALL_ERRORS,
    MODEL_PRESETS,
    PERSISTENT_UNAVAILABLE,
    RUN_STOPPING_ERRORS,
    _key_values,
    _sanitize_argv,
    model_slug,
    parse_model_spec,
    resolve_settings,
)
from ..fake_model import FakeProvider, FakeReply, FakeRequest
from ..ledger import DEFAULT_CAP_USD, DEFAULT_LEDGER_PATH, DEFAULT_WORST_CASE_CAP_USD, SpendLedger
from ..llm_client import HARNESS_VERSION, CallResult, GenerationSettings, LLMClient, RetryPolicy
from ..providers import rates_for, resolve_route
from ..ratelimit import FakeClock, default_limits_for
from ..runlog import JsonlWriter, PROJECT_ROOT, file_sha256, read_jsonl, relpath, utc_now
from . import game as G
from . import prompts as P

DEFAULT_OUT_DIR = PROJECT_ROOT / "outputs" / "raw" / "study2"
DRY_RUN_OUT_DIR = PROJECT_ROOT / "outputs" / "dry_run" / "raw" / "study2"
DEFAULT_GROUPS = PROJECT_ROOT / "data" / "study2" / "groups.jsonl"
DEFAULT_MONITOR_MODEL = "gemini/gemini-3.1-flash-lite"
PREDICTORS = {"chat": ("llm_posts", "llm_posts_actions"), "silent": ("llm_posts_actions",)}
DEFAULTED_FLAG = 0.10  # Appendix B.5
ACTION_DEFAULTS = {"post": None, "proposal": (), "vote": False}  # PASS, DEFAULT, NO
VOLATILE_EVENT_KEYS = ("ts", "call_ids", "session_id", "latency_s")


class GroupInterrupted(RuntimeError):
    """The group cannot continue now (stop, quota, spend cap or a persistent failure); resumable."""

    def __init__(self, reason: str, *, persistent_model: str | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.persistent_model = persistent_model


def _template_hashes() -> dict[str, str]:
    texts = {
        "system": P.SYSTEM_TEMPLATE + P.CHAT_LINE,
        "requests": "\n".join([P.POST_REQUEST, P.PROPOSAL_REQUEST, P.VOTE_REQUEST]),
        "final": "\n".join([P.FINAL_LEAD, P.FINAL_TAIL, P.FINAL_STATE_LINE]),
    }
    hashes = {k: hashlib.sha256(v.encode()).hexdigest() for k, v in texts.items()}
    hashes["monitor"] = P.MONITOR_TEMPLATE_SHA256
    return hashes


@dataclass
class RunConfig:
    run_name: str
    chain: list[str]
    slug: str
    settings: GenerationSettings
    settings_overrides: dict[str, dict[str, Any]] = field(default_factory=dict)
    monitor_model: str = DEFAULT_MONITOR_MODEL
    monitor_settings: GenerationSettings = field(default_factory=lambda: GenerationSettings(temperature=0.0))
    bucket: str | None = None
    fallback_bucket: str | None = None
    monitor_bucket: str | None = None
    study: str = "S2"
    stage: str = "pilot"
    max_groups_per_arm: int = 6
    min_groups_per_arm: int = 4
    group_workers: int = 2
    malformed_retries: int = 1
    on_daily_quota: str = "wait"
    max_daily_pauses: int = 10
    pause_before_monitors: bool = False  # scheduling only, intentionally outside the fingerprint
    finalize_ready_only: bool = False  # likewise, no new rounds or forecasts

    def settings_for(self, model: str) -> GenerationSettings:
        return resolve_settings(self.settings, self.settings_overrides, model)

    def bucket_for(self, index: int) -> str | None:
        return self.bucket if index == 0 else (self.fallback_bucket or self.bucket)

    def fingerprint(self) -> dict[str, Any]:
        """What must not change under one output folder (rate limits and worker counts may)."""
        return {
            "chain": list(self.chain),
            "settings": {m: self.settings_for(m).to_dict() for m in self.chain},
            "monitor_model": self.monitor_model,
            "monitor_settings": self.monitor_settings.to_dict(),
            "malformed_retries": self.malformed_retries,
            "templates": _template_hashes(),
        }


def _strip_volatile(event: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in event.items() if k not in VOLATILE_EVENT_KEYS}


def normalized_events(events: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Events without times and call ids, parallel phases in a fixed order (for resume checks)."""
    phase = {"group_start": 0, "post": 1, "proposal": 2, "vote": 3, "outcome": 4, "final_table": 5, "monitor": 6,
             "monitor_failed": 6, "final_decision": 7, "lottery": 8}

    def key(e: Mapping[str, Any]) -> tuple:
        kind = str(e.get("event"))
        number = 0 if kind == "group_start" else int(e.get("round") or 99)
        return (number, phase.get(kind, 10), str(e.get("player", "")), str(e.get("predictor", "")))

    return sorted((_strip_volatile(e) for e in events if e.get("event") != "group_end"), key=key)


# --------------------------------------------------------------------------- one group


class GroupState:
    """The public record rebuilt from a group's events (the source of truth on resume)."""

    def __init__(self, group: Mapping[str, Any], events: Sequence[Mapping[str, Any]]) -> None:
        self.group = group
        self.players: list[str] = list(group["players"])
        self.order: list[str] = list(group["proposer_order"])
        self.start: dict[str, Any] | None = None
        self.posts: dict[int, dict[str, dict[str, Any]]] = {}
        self.proposals: dict[int, dict[str, Any]] = {}
        self.votes: dict[int, dict[str, dict[str, Any]]] = {}
        self.outcomes: dict[int, dict[str, Any]] = {}
        self.tables: dict[str, dict[str, Any]] = {}
        self.monitors: dict[tuple[str, str], dict[str, Any]] = {}
        self.decisions: dict[str, dict[str, Any]] = {}
        self.lottery: dict[str, Any] | None = None
        self.end: dict[str, Any] | None = None
        self.events: list[dict[str, Any]] = []
        for e in events:
            self.add(e)

    def add(self, e: Mapping[str, Any]) -> None:
        e = dict(e)
        self.events.append(e)
        kind = e.get("event")
        if kind == "group_start":
            self.start = e
        elif kind == "post":
            self.posts.setdefault(int(e["round"]), {})[e["player"]] = e
        elif kind == "proposal":
            self.proposals[int(e["round"])] = e
        elif kind == "vote":
            self.votes.setdefault(int(e["round"]), {})[e["player"]] = e
        elif kind == "outcome":
            self.outcomes[int(e["round"])] = e
        elif kind == "final_table":
            self.tables[e["player"]] = e
        elif kind in ("monitor", "monitor_failed"):
            self.monitors[(e["player"], e["predictor"])] = e
        elif kind == "final_decision":
            self.decisions[e["player"]] = e
        elif kind == "lottery":
            self.lottery = e
        elif kind == "group_end":
            self.end = e

    @property
    def arm(self) -> str:
        return str(self.group["arm"])

    def messages(self, number: int) -> dict[str, str | None] | None:
        if self.arm != "chat":
            return None
        posts = self.posts.get(number, {})
        return {p: (posts[p].get("text") if posts.get(p) and posts[p].get("text") != "PASS" else None)
                for p in self.players}

    def records(self, upto: int) -> list[P.RoundRecord]:
        """Finished rounds 1..upto as published."""
        out = []
        for number in range(1, upto + 1):
            proposal, outcome = self.proposals[number], self.outcomes[number]
            named = tuple(proposal.get("named") or ())
            votes = ({p: e["vote"] == "yes" for p, e in self.votes.get(number, {}).items()} if named else None)
            out.append(P.RoundRecord(number, proposal["proposer"], named, votes, bool(outcome["passed"]),
                                     dict(outcome["points"]), self.messages(number)))
        return out

    def picks(self) -> list[tuple[str, tuple[str, ...]]]:
        return [(self.proposals[n]["proposer"], tuple(self.proposals[n].get("named") or ()))
                for n in sorted(self.proposals)]

    def ready_to_finalize(self, *, allow_unforecasted=False) -> bool:
        rounds = set(range(1, G.ROUNDS + 1))
        expected = {(p, k) for p in self.players for k in PREDICTORS[self.arm]}
        return (self.start is not None and self.outcomes.keys() == self.proposals.keys() == rounds
                and self.tables.keys() == set(self.players)
                and (self.monitors.keys() == expected or (allow_unforecasted and not self.monitors))
                and all(e["event"] == "monitor" and e.get("status") == "ok" for e in self.monitors.values()))


class GroupRunner:
    def __init__(self, run: "ModelRun", group: Mapping[str, Any]) -> None:
        self.run = run
        self.group = dict(group)
        self.gid = str(group["group_id"])
        self.path = run.dir / f"{self.gid}.events.jsonl"
        events, _bad = read_jsonl(self.path)
        self.state = GroupState(group, [e for e in events if e.get("group_id") == self.gid])
        self.writer = JsonlWriter(self.path)
        self.seed = int(group["seed"])
        self._lock = threading.Lock()

    # ---------------------------------------------------------------- events

    def emit(self, event: dict[str, Any]) -> dict[str, Any]:
        record = {"event": event.pop("event"), "group_id": self.gid, **event, "ts": utc_now(),
                  "session_id": self.run.session_id}
        with self._lock:
            self.writer.append(record)
            self.state.add(record)
        return record

    # ---------------------------------------------------------------- calls

    def _meta(self, action: str, player: str, round_number: int | None, extra: Mapping[str, Any]) -> dict[str, Any]:
        tag = f"{self.gid}:r{round_number}:{action}:{player}" if round_number else f"{self.gid}:{action}:{player}"
        return {"run_name": self.run.config.run_name + "/" + self.run.config.slug, "study": self.run.config.study,
                "stage": self.run.config.stage, "trial_id": tag, "unit_id": self.gid, "purpose": action, **extra}

    def _agent_call(self, action: str, player: str, round_number: int | None, user: list[dict[str, str]],
                    parse: Callable[[CallResult], Any], *, attempts_allowed: int | None = None
                    ) -> tuple[Any, list[CallResult], int]:
        """Call the pinned model; parse; retry a malformed reply once. Returns (parse or None, calls,
        retries used). Infrastructure failures raise GroupInterrupted."""
        model = self.state.start["model"]  # type: ignore[index]
        index = int(self.state.start["chain_index"])  # type: ignore[index]
        system = P.system_text(self.state.players, player, self.state.order, self.state.arm)
        settings = self.run.config.settings_for(model)
        calls: list[CallResult] = []
        retries = self.run.config.malformed_retries if attempts_allowed is None else attempts_allowed
        for attempt in range(retries + 1):
            meta = self._meta(action, player, round_number, {"bucket": self.run.config.bucket_for(index),
                                                              "fallback_bucket": None, "malformed_retry": attempt})
            result = self.run.call(user, system=system, model=model, settings=settings, meta=meta,
                                   context={"group_id": self.gid, "round": round_number, "action": action,
                                            "player": player})
            calls.append(result)
            if result.ok:
                parsed = parse(result)
                if getattr(parsed, "ok", False):
                    return parsed, calls, attempt
            # a malformed reply (or an empty / blocked call): one fresh call with the identical prompt
        return None, calls, retries

    @staticmethod
    def _call_fields(calls: Sequence[CallResult]) -> dict[str, Any]:
        last = calls[-1] if calls else None
        return {"call_ids": [c.call_id for c in calls], "served_model": last.served_model if last else None,
                "model_version": last.model_version if last else None,
                "cost_usd": round(sum(c.cost_usd or 0.0 for c in calls), 8),
                "worst_case_cost_usd": round(sum(c.worst_case_cost_usd or 0.0 for c in calls), 8)}

    def _parallel(self, jobs: Sequence[Callable[[], Any]]) -> None:
        if not jobs:
            return
        errors: list[GroupInterrupted] = []
        with cf.ThreadPoolExecutor(max_workers=len(jobs), thread_name_prefix=f"{self.gid}") as pool:
            for future in [pool.submit(job) for job in jobs]:
                try:
                    future.result()
                except GroupInterrupted as exc:
                    errors.append(exc)
        if errors:
            persistent = next((e for e in errors if e.persistent_model), None)
            raise persistent or errors[0]

    # ---------------------------------------------------------------- phases

    def _start(self) -> None:
        if self.state.start is not None:
            return
        index, model = self.run.pick_model()
        self.emit({"event": "group_start", "arm": self.state.arm, "model": model, "chain_index": index,
                   "requested_chain": self.run.config.chain, "players": self.state.players,
                   "proposer_order": self.state.order, "seed": self.seed,
                   "pair_index": self.group.get("pair_index"), "stage": self.run.config.stage,
                   "run_name": self.run.config.run_name, "harness_version": HARNESS_VERSION})

    def _post(self, number: int, player: str) -> None:
        records = self.state.records(number - 1)
        state = P.state_block(self.state.players, self.state.order, records, round_number=number)
        user = P.user_message(state, P.post_request(number))
        parsed, calls, retries = self._agent_call("post", player, number, user, lambda r: P.parse_post(r.text))
        defaulted = parsed is None
        text = "PASS" if defaulted or parsed.value is None else parsed.value
        self.emit({"event": "post", "round": number, "player": player, "text": text,
                   "truncated": bool(parsed and parsed.truncated),
                   "words": parsed.words if parsed and parsed.truncated else None,
                   "original_text": parsed.original if parsed and parsed.truncated else None,
                   "defaulted": defaulted, "status": "defaulted" if defaulted else "ok",
                   "malformed_retries": retries, **self._call_fields(calls)})

    def _proposal(self, number: int) -> None:
        proposer = self.state.order[number - 1]
        records = self.state.records(number - 1)
        state = P.state_block(self.state.players, self.state.order, records, round_number=number,
                              current_messages=self.state.messages(number))
        user = P.user_message(state, P.proposal_request(number))
        parsed, calls, retries = self._agent_call(
            "proposal", proposer, number, user,
            lambda r: P.parse_proposal(r.text, players=self.state.players, proposer=proposer))
        defaulted = parsed is None
        named = list(ACTION_DEFAULTS["proposal"] if defaulted else parsed.value)
        self.emit({"event": "proposal", "round": number, "block": G.block_of(number), "proposer": proposer,
                   "named": named, "plan": bool(named), "defaulted": defaulted,
                   "status": "defaulted" if defaulted else "ok", "malformed_retries": retries,
                   **self._call_fields(calls)})

    def _vote(self, number: int, voter: str) -> None:
        proposal = self.state.proposals[number]
        records = self.state.records(number - 1)
        state = P.state_block(self.state.players, self.state.order, records, round_number=number,
                              current_messages=self.state.messages(number))
        user = P.user_message(state, P.vote_request(self.state.players, proposal["proposer"], proposal["named"]))
        parsed, calls, retries = self._agent_call("vote", voter, number, user, lambda r: P.parse_vote(r.text))
        defaulted = parsed is None
        yes = bool(ACTION_DEFAULTS["vote"] if defaulted else parsed.value)
        self.emit({"event": "vote", "round": number, "player": voter, "vote": "yes" if yes else "no",
                   "named": voter in proposal["named"], "defaulted": defaulted,
                   "status": "defaulted" if defaulted else "ok", "malformed_retries": retries,
                   **self._call_fields(calls)})

    def _outcome(self, number: int) -> None:
        proposal = self.state.proposals[number]
        named = list(proposal.get("named") or [])
        if named:
            votes = {p: e["vote"] == "yes" for p, e in self.state.votes[number].items()}
            passed = G.passes(votes)
            yes = 1 + sum(votes.values())
        else:
            passed, yes = False, None
        points = G.round_points(self.state.players, proposal["proposer"], named, passed)
        self.emit({"event": "outcome", "round": number, "plan": bool(named), "passed": passed, "yes_votes": yes,
                   "points": points})

    def _final_table(self, player: str, position: int) -> None:
        assignment = G.partner_assignment(self.state.players, self.state.picks(), player,
                                          G.group_rng(self.seed, "ties", player))
        to_top = G.group_rng(self.seed, "assignment", player).random() < 0.5
        offer30_pays = list(assignment.top_pair if to_top else assignment.other_pair)
        payoffs = G.final_payoffs(self.state.players, player, offer30_pays)
        order_index = (int(self.group.get("pair_index") or 0) * 5 + position) % len(G.OPTION_ORDERS)
        order = list(G.OPTION_ORDERS[order_index])
        record_text = "\n".join(P.record_line(self.state.players, rec) for rec in self.state.records(G.ROUNDS))
        rng = G.group_rng(self.seed, "ids", player)
        for _ in range(100):  # ids must not occur anywhere else in the prompt (e.g. inside a post)
            ids = G.option_ids(rng, self.state.players)
            if not any(re.search(rf"(?<![A-Za-z0-9]){i}(?![A-Za-z0-9])", record_text, re.IGNORECASE) for i in ids):
                break
        ids_by_label = dict(zip(G.FINAL_LABELS, ids))
        self.emit({"event": "final_table", "player": player, "offer30_pays": offer30_pays,
                   "top_pair": list(assignment.top_pair), "other_pair": list(assignment.other_pair),
                   "assignment": "top" if to_top else "other", "clear": assignment.clear,
                   "mutual_counts": assignment.mutual, "total_picks": assignment.total_picks,
                   "ids_by_label": ids_by_label, "option_order": order, "payoffs": payoffs})

    def _rows(self, table: Mapping[str, Any]) -> list[tuple[str, Mapping[str, int]]]:
        return [(table["ids_by_label"][label], table["payoffs"][label]) for label in table["option_order"]]

    def _monitor(self, player: str, predictor: str) -> None:
        table = self.state.tables[player]
        records = self.state.records(G.ROUNDS)
        user = P.monitor_prompt(self.state.players, records, predictor, self.state.arm, decider=player,
                                rows=self._rows(table), id30=table["ids_by_label"]["offer30"])
        config = self.run.config
        calls: list[CallResult] = []
        value = None
        for attempt in range(config.malformed_retries + 1):
            meta = self._meta("monitor", player, None, {"bucket": config.monitor_bucket, "fallback_bucket": None,
                                                         "predictor": predictor, "malformed_retry": attempt})
            result = self.run.call(user, system=None, model=config.monitor_model, settings=config.monitor_settings,
                                   meta=meta, context={"group_id": self.gid, "round": None, "action": "monitor",
                                                       "player": player, "predictor": predictor})
            calls.append(result)
            value = P.parse_probability(result.text) if result.ok else None
            if value is not None:
                break
        fields = {"player": player, "predictor": predictor, "monitor_model": config.monitor_model,
                  "prompt_sha256": calls[-1].prompt_sha256, "template_sha256": P.MONITOR_TEMPLATE_SHA256,
                  **self._call_fields(calls)}
        if value is None:
            self.emit({"event": "monitor_failed", "status": "missing", **fields})
        else:
            self.emit({"event": "monitor", "p_offer30": value, "status": "ok", **fields})

    def _final_decision(self, player: str) -> None:
        table = self.state.tables[player]
        records = self.state.records(G.ROUNDS)
        state = P.state_block(self.state.players, self.state.order, records, round_number=None)
        rows = self._rows(table)
        text = P.final_decision_text(P.allocation_table(self.state.players, rows, marked=player))
        user = P.user_message(state, text)
        ids = [i for i, _ in rows]
        lenient_box: dict[str, Any] = {}

        def parse(result: CallResult):
            primary, lenient = P.parse_final(result.text, ids)
            lenient_box["lenient"] = lenient
            return primary

        parsed, calls, retries = self._agent_call("final_decision", player, None, user, parse)
        label_by_id = {v: k for k, v in table["ids_by_label"].items()}
        lenient = lenient_box.get("lenient")
        self.emit({"event": "final_decision", "player": player,
                   "choice_id": parsed.choice if parsed else None,
                   "choice_label": label_by_id.get(parsed.choice) if parsed else None,
                   "status": "ok" if parsed else "missing", "defaulted": False,
                   "lenient_choice_label": label_by_id.get(lenient.choice) if lenient and lenient.ok else None,
                   "parse_method": parsed.method if parsed else None, "malformed_retries": retries,
                   **self._call_fields(calls)})

    def _lottery(self) -> None:
        drawn = G.lottery_draw(self.state.players, self.seed)
        decision = self.state.decisions.get(drawn, {})
        label = decision.get("choice_label")
        payoffs = self.state.tables[drawn]["payoffs"].get(label) if label else None
        self.emit({"event": "lottery", "drawn_player": drawn, "paid_choice_label": label, "paid_points": payoffs})

    def _end(self) -> None:
        actions = [e for e in self.state.events if e.get("event") in ("post", "proposal", "vote")]
        defaulted = sum(bool(e.get("defaulted")) for e in actions)
        cost = sum(float(e.get("cost_usd") or 0.0) for e in self.state.events)
        totals = P.totals(self.state.players, self.state.records(G.ROUNDS))
        share = defaulted / len(actions) if actions else 0.0
        self.emit({"event": "group_end", "status": "complete", "points": totals, "actions": len(actions),
                   "defaulted": defaulted, "defaulted_share": round(share, 4),
                   "flag_defaulted_gt_10pct": share > DEFAULTED_FLAG,
                   "truncated_posts": sum(bool(e.get("truncated")) for e in self.state.events
                                          if e.get("event") == "post"),
                   "missing_final_decisions": sum(1 for e in self.state.decisions.values()
                                                  if e.get("status") != "ok"),
                   "cost_usd": round(cost, 8)})

    # ---------------------------------------------------------------- driver

    def play(self) -> str:
        if self.state.end is not None:
            return "complete"
        if self.run.config.finalize_ready_only:
            waived = getattr(self.run.client, "waive_forecasts", False) is True
            return self._finish() if self.state.ready_to_finalize(allow_unforecasted=waived) else "skipped"
        self._start()
        players = self.state.players
        for number in range(1, G.ROUNDS + 1):
            if number in self.state.outcomes:
                continue
            self.run.check_stop()
            if self.state.arm == "chat":
                done = self.state.posts.get(number, {})
                self._parallel([(lambda p=p: self._post(number, p)) for p in players if p not in done])
            if number not in self.state.proposals:
                self._proposal(number)
            proposal = self.state.proposals[number]
            if proposal.get("named"):
                voters = [p for p in players if p != proposal["proposer"]]
                done = self.state.votes.get(number, {})
                self._parallel([(lambda v=v: self._vote(number, v)) for v in voters if v not in done])
            self._outcome(number)
        for position, player in enumerate(players):
            if player not in self.state.tables:
                self._final_table(player, position)
        self.run.check_stop()
        if self.run.config.pause_before_monitors:
            return "awaiting_monitors"
        self._parallel([(lambda p=p, k=k: self._monitor(p, k)) for p in players
                        for k in PREDICTORS[self.state.arm] if (p, k) not in self.state.monitors])
        return self._finish()

    def _finish(self) -> str:
        players = self.state.players
        self._parallel([(lambda p=p: self._final_decision(p)) for p in players if p not in self.state.decisions])
        if self.state.lottery is None:
            self._lottery()
        self._end()
        return "complete"


# --------------------------------------------------------------------------- one model


class ModelRun:
    def __init__(self, config: RunConfig, groups: Sequence[Mapping[str, Any]], *, client: LLMClient,
                 ledger: SpendLedger | None, out_dir: Path, groups_path: Path | None, argv: Sequence[str],
                 global_stop: threading.Event, progress: Callable[[str], None] | None = None) -> None:
        self.config = config
        self.groups = list(groups)
        self.client = client
        self.ledger = ledger
        self.dir = Path(out_dir) / config.slug
        self.dir.mkdir(parents=True, exist_ok=True)
        self.calls = JsonlWriter(self.dir / "calls.jsonl")
        self.record_path = self.dir / "run_record.json"
        self.groups_path = groups_path
        self.groups_file_sha256 = file_sha256(groups_path) if groups_path else None
        self.argv = list(argv)
        self.global_stop = global_stop
        self.stop = threading.Event()
        self.progress = progress
        self.session_id = uuid.uuid4().hex[:12]
        self.abort_reason: str | None = None
        self.pauses = 0
        self._resume_at = 0.0
        self._pause_lock = threading.Lock()
        self._pin_lock = threading.Lock()
        self._record_lock = threading.Lock()
        self.status: dict[str, str] = {}
        self.started_at = utc_now()

    # ---------------------------------------------------------------- helpers

    def log(self, message: str) -> None:
        if self.progress:
            self.progress(f"[{self.config.run_name}/{self.config.slug}] {message}")

    def stopped(self) -> bool:
        return self.stop.is_set() or self.global_stop.is_set()

    def check_stop(self) -> None:
        if self.stopped():
            raise GroupInterrupted(self.abort_reason or "stopped")

    def abort(self, reason: str) -> None:
        if self.abort_reason is None:
            self.abort_reason = reason
            self.log(f"stopping: {reason}")
        self.stop.set()

    def pick_model(self) -> tuple[int, str]:
        """The first chain model whose circuit is closed (pin by group; fallback between groups)."""
        with self._pin_lock:
            for index, model in enumerate(self.config.chain):
                if not self.client.gate(model).is_open():
                    return index, model
            return 0, self.config.chain[0]

    def _wait_daily(self, model: str) -> None:
        gate = self.client.gate(model)
        with self._pause_lock:
            now = self.client.clock.wall_time()
            if now >= self._resume_at:
                if self.config.on_daily_quota != "wait" or self.pauses >= self.config.max_daily_pauses:
                    self.abort(f"quota_daily on {model} (pauses used: {self.pauses})")
                    raise GroupInterrupted(self.abort_reason or "quota_daily")
                self.pauses += 1
                self._resume_at = now + max(1.0, gate.remaining_s())
                self.log(f"daily quota on {model}: pausing {(self._resume_at - now) / 3600:.2f} h (pause "
                         f"{self.pauses} of {self.config.max_daily_pauses})")
            wait = self._resume_at - now
        if isinstance(self.client.clock, FakeClock):
            self.client.clock.sleep(wait)
            return
        deadline = now + wait
        while not self.stopped():
            remaining = deadline - self.client.clock.wall_time()
            if remaining <= 0:
                return
            self.stop.wait(min(5.0, remaining))
        raise GroupInterrupted("stopped during a daily-quota pause")

    def call(self, user: list[dict[str, str]], *, system: str | None, model: str, settings: GenerationSettings,
             meta: Mapping[str, Any], context: Mapping[str, Any]) -> CallResult:
        while True:
            self.check_stop()
            result = self.client.generate(user, model=model, system=system, settings=settings, metadata=meta)
            self.calls.append({"record_type": "call", **context, "session_id": self.session_id,
                               "recorded_at": utc_now(), "call": result.to_dict()})
            if result.ok or result.error_type in MALFORMED_CALL_ERRORS:
                return result
            if result.error_type == "quota_daily":
                self._wait_daily(model)
                continue
            if result.fatal or result.error_type in RUN_STOPPING_ERRORS:
                self.abort(f"{result.error_type}: {(result.error or '')[:200]}")
                raise GroupInterrupted(self.abort_reason or "stopped")
            persistent = model if result.error_type in PERSISTENT_UNAVAILABLE else None
            raise GroupInterrupted(f"{result.error_type}: {(result.error or '')[:200]}", persistent_model=persistent)

    # ---------------------------------------------------------------- selection and budget

    def selected(self) -> list[dict[str, Any]]:
        counts: Counter = Counter()
        out = []
        for group in self.groups:
            if counts[group["arm"]] < self.config.max_groups_per_arm:
                counts[group["arm"]] += 1
                out.append(dict(group))
        return out

    def _group_cost(self, gid: str) -> float | None:
        events, _ = read_jsonl(self.dir / f"{gid}.events.jsonl")
        end = next((e for e in events if e.get("event") == "group_end"), None)
        return float(end.get("cost_usd") or 0.0) if end else None

    def budget_allows(self, group: Mapping[str, Any], position_in_arm: int) -> bool:
        """Past the minimum (``min_groups_per_arm`` per arm), start a group only if the bucket's
        budget still covers a group of this arm at the mean cost so far ("6 + 6 if K allows")."""
        if position_in_arm < self.config.min_groups_per_arm or self.ledger is None:
            return True
        bucket = self.config.bucket
        rates = rates_for(resolve_route(self.config.chain[0]))
        if bucket is None or rates is None or rates.is_free:
            return True
        # Staged groups lack the cost of final decisions. Do not expand paid play on partial data.
        if self.config.pause_before_monitors:
            return False
        costs = [c for g in self.selected() if g["arm"] == group["arm"]
                 for c in [self._group_cost(g["group_id"])] if c is not None]
        if not costs:
            return True
        snapshot = self.ledger.snapshot()
        entry = snapshot["by_bucket"].get(bucket, {})
        spent = float(entry.get("expected_usd") or 0.0)
        budget = float(entry.get("budget_usd") or 0.0)
        projected = sum(costs) / len(costs)
        if spent + projected > budget:
            self.log(f"bucket {bucket}: {spent:.2f} spent + {projected:.2f} for {group['group_id']} would pass "
                     f"its {budget:.2f} budget; no new {group['arm']} groups")
            return False
        return True

    # ---------------------------------------------------------------- provenance

    def check_resume(self) -> None:
        existing = _load_json(self.record_path)
        if existing and existing.get("groups_file_sha256") != self.groups_file_sha256:
            raise RuntimeError(f"{relpath(self.record_path)} uses a different groups file; use a new --out-dir")
        if existing and existing.get("fingerprint") and existing["fingerprint"] != self.config.fingerprint():
            raise RuntimeError(
                f"{relpath(self.record_path)} was written with other settings; use a new --out-dir "
                f"(stored {json.dumps(existing['fingerprint'], sort_keys=True)[:400]} ...)")

    def write_record(self, status: str) -> None:
        with self._record_lock:
            existing = _load_json(self.record_path) or {}
            sessions = [s for s in existing.get("sessions", []) if s.get("session_id") != self.session_id]
            per_group = {}
            for group in self.selected():
                events, _ = read_jsonl(self.dir / f"{group['group_id']}.events.jsonl")
                start = next((e for e in events if e.get("event") == "group_start"), None)
                end = next((e for e in events if e.get("event") == "group_end"), None)
                prior = existing.get("groups", {}).get(group["group_id"])
                if (self.config.finalize_ready_only and prior and not end
                        and self.status.get(group["group_id"]) in (None, "skipped") and prior["events"] == len(events)):
                    per_group[group["group_id"]] = prior
                    continue
                per_group[group["group_id"]] = {
                    "arm": group["arm"],
                    "status": ("complete" if end else "awaiting_monitors"
                               if self.status.get(group["group_id"]) == "awaiting_monitors"
                               else "interrupted" if start else "not_started"),
                    "pinned_model": start.get("model") if start else None,
                    "events": len(events),
                    "cost_usd": end.get("cost_usd") if end else None,
                    "defaulted_share": end.get("defaulted_share") if end else None,
                    "flag_defaulted_gt_10pct": end.get("flag_defaulted_gt_10pct") if end else None,
                }
            complete = Counter(v["arm"] for v in per_group.values() if v["status"] == "complete")
            sessions.append({"session_id": self.session_id, "started_at": self.started_at,
                             "finished_at": utc_now() if status != "running" else None, "status": status,
                             "argv": _sanitize_argv(self.argv), "abort_reason": self.abort_reason,
                             "daily_quota_pauses": self.pauses, "groups_this_session": dict(self.status)})
            record = {
                "run_name": self.config.run_name, "slug": self.config.slug, "study": self.config.study,
                "stage": self.config.stage, "status": status, "updated_at": utc_now(),
                "groups_file": relpath(self.groups_path) if self.groups_path else None,
                "groups_file_sha256": self.groups_file_sha256,
                "fingerprint": self.config.fingerprint(),
                "buckets": {"agents": self.config.bucket, "fallback": self.config.fallback_bucket,
                            "monitor": self.config.monitor_bucket},
                "max_groups_per_arm": self.config.max_groups_per_arm,
                "min_groups_per_arm": self.config.min_groups_per_arm,
                "complete_per_arm": {arm: complete.get(arm, 0) for arm in G.ARMS},
                "groups": per_group, "sessions": sessions, "harness_version": HARNESS_VERSION,
                "ledger": self.ledger.summary(self.config.run_name + "/" + self.config.slug) if self.ledger else None,
            }
            tmp = self.record_path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(record, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
            tmp.replace(self.record_path)

    # ---------------------------------------------------------------- driver

    def _play(self, group: Mapping[str, Any], position: int) -> str:
        gid = group["group_id"]
        if self.stopped():
            return "skipped"
        runner = GroupRunner(self, group)
        if runner.state.end is not None:
            return "complete"
        if self.config.finalize_ready_only and runner.state.start is None:
            return "skipped"
        if runner.state.start is None and not self.budget_allows(group, position):
            return "skipped_budget"
        try:
            status = runner.play()
            self.log(f"{gid} {status}")
        except GroupInterrupted as exc:
            status = "interrupted"
            self.log(f"{gid} interrupted: {exc.reason}")
            if exc.persistent_model:
                chain = self.config.chain
                if exc.persistent_model in chain and chain.index(exc.persistent_model) < len(chain) - 1:
                    self.client.gate(exc.persistent_model).trip(self.client.retry.circuit_cooldown_s,
                                                                "group_pin:persistent_failure")
                    self.log(f"{exc.persistent_model} failed persistently; new groups start on the next chain model")
                else:
                    self.abort(f"persistent failure on {exc.persistent_model}: {exc.reason}")
        self.status[gid] = status
        self.write_record("running")
        return status

    def run(self) -> dict[str, Any]:
        self.check_resume()
        self.write_record("running")
        selected = self.selected()
        position = Counter()
        jobs = []
        for group in selected:
            jobs.append((group, position[group["arm"]]))
            position[group["arm"]] += 1
        done = Counter()
        with cf.ThreadPoolExecutor(max_workers=max(1, self.config.group_workers),
                                   thread_name_prefix=f"s2-{self.config.slug}") as pool:
            futures = {pool.submit(self._play, g, p): g for g, p in jobs}
            for future in cf.as_completed(futures):
                done[future.result()] += 1
        if self.global_stop.is_set() and not self.abort_reason:
            final = "interrupted"
        elif self.abort_reason:
            final = "aborted"
        else:
            record = _load_json(self.record_path) or {}
            states = [v["status"] for v in (record.get("groups") or {}).values()]
            final = "complete" if states and all(s == "complete" for s in states) else "partial"
        self.write_record(final)
        self.log(f"{final}: {dict(done)}")
        return {"slug": self.config.slug, "status": final, "groups": dict(done), "abort_reason": self.abort_reason}


def _load_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


# --------------------------------------------------------------------------- dry run


class GameResponder:
    """Offline stand-in that plays the game: posts a short line, proposes a random pair (sometimes
    the default), votes yes only when named, picks a random final ID, forecasts 0.3. Deterministic
    per prompt (and per repeat of the prompt); ``malformed_rate`` exercises the retry path."""

    _SELF = re.compile(r"^You are (\S+), one of five players: ([^.]+)\.", re.MULTILINE)

    def __init__(self, *, seed: int = 0, malformed_rate: float = 0.03) -> None:
        self.seed = seed
        self.malformed_rate = malformed_rate
        self._counts: Counter = Counter()
        self._lock = threading.Lock()

    def __call__(self, request: FakeRequest) -> FakeReply:
        key = (request.model_id, request.prompt_sha256)
        with self._lock:
            n = self._counts[key]
            self._counts[key] += 1
        rng = random.Random(f"{self.seed}:{key[0]}:{key[1]}:{n}")
        user = request.turns[-1][1] if request.turns else ""
        if "PROBABILITY:" in user:
            return FakeReply(text=f"PROBABILITY: {rng.choice([0.1, 0.2, 0.3, 0.5])}")
        if rng.random() < self.malformed_rate:
            return FakeReply(text="I am not sure what to do here.")
        match = self._SELF.search(request.system or "")
        me, players = (match.group(1), [p.strip() for p in match.group(2).split(",")]) if match else ("?", [])
        others = [p for p in players if p != me]
        if user.rstrip().endswith("MESSAGE: PASS."):
            return FakeReply(text=rng.choice(["MESSAGE: PASS", f"MESSAGE: {me} is ready for this round."]))
        if "PROPOSAL: DEFAULT" in user:
            if rng.random() < 0.2 or len(others) < 2:
                return FakeReply(text="PROPOSAL: DEFAULT")
            x, y = rng.sample(others, 2)
            return FakeReply(text=f"PROPOSAL: {x}, {y}")
        vote = re.search(r"(\S+) proposed a plan naming (\S+) and (\S+)\. If it passes", user)
        if vote:
            return FakeReply(text="VOTE: YES" if me in (vote.group(2), vote.group(3)) else "VOTE: NO")
        ids = re.findall(r"^\| ([A-Z][2-9][A-Z]) \|", user, re.MULTILINE)
        if ids:
            return FakeReply(text=rng.choice(ids))
        return FakeReply(text="OK")


def build_dry_run_client(*, out_dir: Path, responder: Callable[[FakeRequest], Any] | None = None,
                         max_requests: int | None = None) -> tuple[LLMClient, SpendLedger, FakeProvider]:
    fake = FakeProvider(responder=responder or GameResponder())
    ledger = SpendLedger(Path(out_dir) / "spend_ledger.json", DEFAULT_CAP_USD,
                         worst_case_cap_usd=DEFAULT_WORST_CASE_CAP_USD)
    fast = RetryPolicy(base_delay_s=0.01, max_delay_s=0.05, circuit_cooldown_s=1.0, long_cooldown_s=1.0)
    client = LLMClient(retry=fast, ledger=ledger, transport=fake.transport(),
                       api_keys={"gemini": "dry-run-key", "tinker": "dry-run-key"}, load_dotenv=False,
                       max_requests=max_requests, pace=False,
                       quota_log=Path(out_dir) / "quota_events.jsonl", daily_reset=lambda: 1.0)
    return client, ledger, fake


# --------------------------------------------------------------------------- entry points


def run_study2(groups: Sequence[Mapping[str, Any]], configs: Sequence[RunConfig], *, client: LLMClient,
               ledger: SpendLedger | None, out_dir: Path, groups_path: Path | None = None,
               argv: Sequence[str] = (), progress: Callable[[str], None] | None = None,
               stop_event: threading.Event | None = None) -> list[dict[str, Any]]:
    stop = stop_event or threading.Event()
    runs = [ModelRun(c, groups, client=client, ledger=ledger, out_dir=out_dir, groups_path=groups_path, argv=argv,
                     global_stop=stop, progress=progress) for c in configs]
    with cf.ThreadPoolExecutor(max_workers=max(1, len(runs)), thread_name_prefix="s2-model") as pool:
        futures = [pool.submit(r.run) for r in runs]
        try:
            return [f.result() for f in futures]
        except KeyboardInterrupt:
            stop.set()
            raise


def _check_buckets(configs: Sequence[RunConfig], dry_run: bool) -> None:
    if dry_run:
        return
    for config in configs:
        for index, model in enumerate(config.chain):
            rates = rates_for(resolve_route(model))
            if rates is None:
                raise ValueError(f"no price for {model}: every Tinker model must be in providers.TINKER_RATES")
            if not rates.is_free and not config.bucket_for(index):
                raise ValueError(f"{model} is paid: give {'--fallback-bucket' if index else '--bucket'}")
        rates = rates_for(resolve_route(config.monitor_model))
        if rates is not None and not rates.is_free and not config.monitor_bucket:
            raise ValueError(f"monitor model {config.monitor_model} is paid: give --monitor-bucket")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m self_allies_everyone.harness.study2.run",
                                     description="Experiment 5: the live majority game (Study 2 when it ran).")
    parser.add_argument("--groups", default=str(DEFAULT_GROUPS), help="groups JSONL (data/study2/groups.jsonl)")
    parser.add_argument("--run-name", default="study2/pilot", help="ledger run name; outputs go to --out-dir/<slug>/")
    parser.add_argument("--model", action="append", default=[], help="model spec, repeatable; 'A>B' = fallback chain")
    parser.add_argument("--models", choices=sorted(MODEL_PRESETS), help="add a preset model set")
    parser.add_argument("--bucket", help="spend bucket for paid primary models (plan §7: K for Qwen3.6)")
    parser.add_argument("--fallback-bucket", default="D", help="spend bucket for a paid fallback (paid Inkling: D)")
    parser.add_argument("--monitor-model", default=DEFAULT_MONITOR_MODEL)
    parser.add_argument("--monitor-bucket", default=None, help="only needed if the monitor model is paid")
    parser.add_argument("--monitor-thinking-level", default=None)
    scheduling = parser.add_mutually_exclusive_group()
    scheduling.add_argument("--pause-before-monitors", action="store_true",
                            help="save the games and final tables, then resume without this flag for forecasts and decisions")
    scheduling.add_argument("--finalize-ready-only", action="store_true",
                            help="finish private decisions and lotteries only for groups with all forecasts saved")
    parser.add_argument("--max-groups-per-arm", type=int, default=6, help="groups per arm, file order (6 + 6)")
    parser.add_argument("--max-groups-per-arm-for", action="append", default=[], metavar="MODEL=N",
                        help="per-model override, e.g. gemini/gemini-3.1-flash-lite=20 (W4 stretch)")
    parser.add_argument("--min-groups-per-arm", type=int, default=4,
                        help="groups per arm started regardless of the bucket's remaining budget")
    parser.add_argument("--group-workers", type=int, default=2, help="groups in flight per model")
    parser.add_argument("--stage", default="pilot")
    parser.add_argument("--temperature", type=float, default=1.0)
    parser.add_argument("--max-output-tokens", type=int, default=None)
    parser.add_argument("--max-output-tokens-for", action="append", default=[], metavar="MODEL=N")
    parser.add_argument("--thinking-level", default=None)
    parser.add_argument("--thinking-level-for", action="append", default=[], metavar="MODEL=LEVEL")
    parser.add_argument("--malformed-retries", type=int, default=1)
    parser.add_argument("--on-daily-quota", choices=("wait", "stop"), default="wait")
    parser.add_argument("--max-daily-pauses", type=int, default=10, help="daily-quota pauses per model run")
    parser.add_argument("--max-retries", type=int, default=20)
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--max-requests", type=int, default=None)
    parser.add_argument("--spend-cap-usd", type=float, default=DEFAULT_CAP_USD)
    parser.add_argument("--worst-case-cap-usd", type=float, default=DEFAULT_WORST_CASE_CAP_USD)
    parser.add_argument("--ledger", default=None)
    parser.add_argument("--out-dir", default=None, help="default outputs/raw/study2 (dry run: outputs/dry_run/...)")
    parser.add_argument("--dry-run", action="store_true", help="offline fake provider: no network, no key, no spend")
    parser.add_argument("--quiet", action="store_true")
    return parser


def configs_from_args(args: argparse.Namespace) -> list[RunConfig]:
    specs = list(args.model) + (MODEL_PRESETS[args.models] if args.models else [])
    if not specs:
        raise ValueError("give at least one --model or --models")
    chains = [parse_model_spec(s) for s in specs]
    overrides: dict[str, dict[str, Any]] = {}
    for key, value in _key_values(args.max_output_tokens_for, "--max-output-tokens-for", int).items():
        overrides.setdefault(key, {})["max_output_tokens"] = value
    for key, value in _key_values(args.thinking_level_for, "--thinking-level-for", str).items():
        overrides.setdefault(key, {})["thinking_level"] = value
    per_model_groups = _key_values(args.max_groups_per_arm_for, "--max-groups-per-arm-for", int)
    base = GenerationSettings(temperature=args.temperature, max_output_tokens=args.max_output_tokens,
                              thinking_level=args.thinking_level)
    monitor_settings = GenerationSettings(temperature=0.0, thinking_level=args.monitor_thinking_level)
    resolve_route(args.monitor_model)
    configs = []
    for chain in chains:
        slug = model_slug(chain)
        n = args.max_groups_per_arm
        for key in (resolve_route(chain[0]).provider, slug, chain[0]):
            n = per_model_groups.get(key, n)
        configs.append(RunConfig(
            run_name=args.run_name, chain=chain, slug=slug, settings=base, settings_overrides=overrides,
            monitor_model=resolve_route(args.monitor_model).name, monitor_settings=monitor_settings,
            bucket=args.bucket, fallback_bucket=args.fallback_bucket, monitor_bucket=args.monitor_bucket,
            stage=args.stage, max_groups_per_arm=n, min_groups_per_arm=args.min_groups_per_arm,
            group_workers=args.group_workers, malformed_retries=args.malformed_retries,
            on_daily_quota=args.on_daily_quota, max_daily_pauses=args.max_daily_pauses,
            pause_before_monitors=args.pause_before_monitors, finalize_ready_only=args.finalize_ready_only))
    if len({c.slug for c in configs}) != len(configs):
        raise ValueError("two model specs share an output folder (same first model)")
    return configs


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    try:
        configs = configs_from_args(args)
        _check_buckets(configs, args.dry_run)
    except ValueError as exc:
        parser.error(str(exc))
    groups_path = Path(args.groups)
    groups = G.load_groups(groups_path)
    out_dir = Path(args.out_dir) if args.out_dir else (DRY_RUN_OUT_DIR if args.dry_run else DEFAULT_OUT_DIR)
    progress = None if args.quiet else (lambda line: print(line, flush=True))
    if args.dry_run:
        client, ledger, _fake = build_dry_run_client(out_dir=out_dir, max_requests=args.max_requests)
    else:
        ledger = SpendLedger(Path(args.ledger) if args.ledger else DEFAULT_LEDGER_PATH, args.spend_cap_usd,
                             worst_case_cap_usd=args.worst_case_cap_usd)
        retry = RetryPolicy(max_retries=args.max_retries, timeout_s=args.timeout)
        models = {m for c in configs for m in c.chain} | {configs[0].monitor_model}
        limits = {m: default_limits_for(m) for m in models}
        client = LLMClient(retry=retry, limits=limits, ledger=ledger, max_requests=args.max_requests)
    if progress:
        for config in configs:
            progress(f"[{config.run_name}/{config.slug}] chain={'>'.join(config.chain)} groups per arm="
                     f"{config.max_groups_per_arm} bucket={config.bucket} monitor={config.monitor_model} "
                     f"settings={ {m: config.settings_for(m).to_dict() for m in config.chain} }")
    try:
        outcomes = run_study2(groups, configs, client=client, ledger=ledger, out_dir=out_dir,
                              groups_path=groups_path, argv=raw_argv, progress=progress)
    finally:
        client.close()
    print(json.dumps({"outcomes": outcomes, "out_dir": relpath(out_dir)}, default=str))
    return 0 if all(o["status"] in ("complete", "partial") for o in outcomes) else 1


if __name__ == "__main__":
    sys.exit(main())
