"""One shared, quota-paced settlement of the 20 Tinker groups at the Dec 24 cutoff.

Run from the repo root. Without --dispatch this only audits the existing records.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import time

from . import run as s
from ..ratelimit import ModelLimits

INK = "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free"
QWEN = "tinker/Qwen/Qwen3.6-35B-A3B"
MONITOR = "gemini/gemini-3.1-flash-lite"
RESET = datetime(2026, 12, 25, 8, 2, tzinfo=timezone.utc)
GROUP_SHA = "75333e55faf5a8632499997a54783cc3216518dae1dbe90f867325c8a8999631"
# All public records and final tables, plus the two already settled chat-01 groups.
BASE = {
    INK: (6, "8348bc4544f4fd09f3dca0060c995f63bc177a5b4e3fa76766af002c0ca07105"),
    QWEN: (4, "107c221fc7d976d49ff0d7504d054b48c6e6ff386fac91f258c7e0a48639d01e"),
}
TAIL = {"monitor", "final_decision", "lottery", "group_end"}
ARGS = ["--groups", "self_allies_everyone/data/study2/groups.jsonl", "--run-name", "study2/pilot",
        "--model", INK, "--model", QWEN, "--bucket", "K", "--fallback-bucket", "D",
        "--monitor-model", MONITOR, "--monitor-thinking-level", "high", "--max-output-tokens-for",
        "tinker=8192", "--max-output-tokens-for", QWEN + "=4096", "--max-groups-per-arm", "6",
        "--max-groups-per-arm-for", QWEN + "=4", "--group-workers", "1",
        "--on-daily-quota", "wait", "--max-daily-pauses", "10"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_order(group, events):
    """Prevent any forecast after a decision, even when recovering a partial group."""
    state = s.GroupState(group, [])
    players = set(group["players"])
    for e in events:
        kind = e["event"]
        require(e["group_id"] == group["group_id"] and not state.end, "Wrong group or trailing event")
        if kind in {"monitor", "monitor_failed"}:
            key = e["player"], e["predictor"]
            require(not state.decisions and kind == "monitor" and e["status"] == "ok"
                    and state.tables.keys() == players and e["monitor_model"] == MONITOR
                    and e["player"] in players and e["predictor"] in s.PREDICTORS[group["arm"]]
                    and key not in state.monitors, "Invalid, repeated or late monitor")
        elif kind == "final_decision":
            require(state.ready_to_finalize() and e["player"] in players and e["player"] not in state.decisions,
                    "Early or repeated decision")
        elif kind == "lottery":
            require(state.decisions.keys() == players and not state.lottery, "Early or repeated lottery")
        elif kind == "group_end":
            require(state.lottery and e["status"] == "complete", "Invalid completion")
        state.add(e)
    return state


def audit(groups, configs):
    require(s.file_sha256(s.DEFAULT_GROUPS) == GROUP_SHA, "Group design changed")
    require([c.chain for c in configs] == [[INK], [QWEN]], "Unexpected routes")
    allowed, remaining = {}, Counter()
    for cfg in configs:
        model = cfg.chain[0]
        pairs, digest = BASE[model]
        folder = s.DEFAULT_OUT_DIR / cfg.slug
        record = json.loads((folder / "run_record.json").read_text())
        selected = {f"s2-{a}-{i:02d}" for a in ("chat", "silent") for i in range(1, pairs + 1)}
        ids = set()
        for arm in ("chat", "silent"):
            candidates = [g["group_id"] for g in groups if g["arm"] == arm]
            ids.update(candidates[:pairs])
        require(record["status"] in {"partial", "complete", "aborted", "interrupted"}
                and record["groups_file_sha256"] == GROUP_SHA and record["fingerprint"] == cfg.fingerprint()
                and record["run_name"] == cfg.run_name and cfg.max_groups_per_arm == pairs
                and ids == selected == record["groups"].keys()
                and {f.name for f in folder.glob("*.events.jsonl")} == {i+".events.jsonl" for i in ids},
                f"Live, incomplete or changed checkpoint: {cfg.slug}")
        h = hashlib.sha256()
        linked = set()
        for g in sorted((g for g in groups if g["group_id"] in ids), key=lambda g: g["group_id"]):
            gid = g["group_id"]
            path = folder / f"{gid}.events.jsonl"
            lines = path.read_bytes().splitlines(keepends=True)
            events = [json.loads(line) for line in lines]
            for line, e in zip(lines, events):
                if gid == "s2-chat-01" or e["event"] not in TAIL:
                    h.update(line)
                linked.update(e.get("call_ids", []))
            state = check_order(g, events)
            require(state.start["model"] == model and state.outcomes.keys() == set(range(1, 11))
                    and state.tables.keys() == set(g["players"]) and state.start["requested_chain"] == [model],
                    f"Unexpected public game: {gid}")
            remaining["forecasts"] += 5 * len(s.PREDICTORS[g["arm"]]) - len(state.monitors)
            remaining["choices"] += 5 - len(state.decisions)
            remaining["lotteries"] += int(not state.lottery)
            remaining["groups"] += int(not state.end)
            allowed[cfg.run_name + "/" + cfg.slug, gid] = cfg, g, path
        require(h.hexdigest() == digest, "Public game or initial settlement changed")
        calls, bad = s.read_jsonl(folder / "calls.jsonl")
        ids = {r["call"]["call_id"] for r in calls}
        require(not bad and len(ids) == len(calls) and linked <= ids
                and all(not r["call"]["ok"] or r["call"]["call_id"] in linked for r in calls),
                "Unreconciled calls, inspect before resuming")
    return allowed, remaining


class SettlementClient(s.LLMClient):
    def __init__(self, allowed, **kwargs):
        self.allowed = allowed
        super().__init__(**kwargs)

    def generate(self, user, *, model, settings, metadata, **kwargs):
        purpose, gid = metadata["purpose"], metadata["unit_id"]
        cfg, group, path = self.allowed[metadata["run_name"], gid]
        player = metadata["trial_id"].split(":")[-1]
        events, bad = s.read_jsonl(path)
        state = check_order(group, events)
        require(not bad and not state.end and player in group["players"] and metadata["fallback_bucket"] is None
                and not kwargs.get("fallback_models") and state.tables.keys() == set(group["players"])
                and state.outcomes.keys() == set(range(1, 11)),
                "Invalid settlement target")
        if purpose == "monitor":
            key = player, metadata["predictor"]
            require(model == MONITOR and settings == cfg.monitor_settings and metadata["bucket"] is None
                    and not state.decisions and key not in state.monitors
                    and key[1] in s.PREDICTORS[group["arm"]], "Invalid forecast dispatch")
        else:
            require(purpose == "final_decision" and model == cfg.chain[0] and settings == cfg.settings_for(model)
                    and metadata["bucket"] == "K" and state.ready_to_finalize()
                    and player not in state.decisions, "Blocked non-final or premature dispatch")
        return super().generate(user, model=model, settings=settings, metadata=metadata, **kwargs)


def inspect():
    args = s.build_parser().parse_args(ARGS)
    configs = s.configs_from_args(args)
    s._check_buckets(configs, False)
    groups = s.G.load_groups(s.DEFAULT_GROUPS)
    allowed, pending = audit(groups, configs)
    ledger = s.SpendLedger(require_bucket=True)
    snap = ledger.snapshot()
    k = snap["by_bucket"]["K"]
    require(snap["cap_usd"] == 25 and snap["worst_case_cap_usd"] == 40 and k["budget_usd"] == 2.5
            and k["stop_at_usd"] == 3 and not snap["reserved_usd"], "Check ledger limits or outstanding holds")
    print("Outstanding", dict(pending), "K expected", k["expected_usd"], flush=True)
    return groups, configs, allowed, ledger, pending


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dispatch", action="store_true")
    dispatch = parser.parse_args(argv).dispatch
    with (s.DEFAULT_OUT_DIR / "tinker_settlement.lock").open("a") as owner:
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        groups, configs, allowed, ledger, pending = inspect()
        if not dispatch or not pending["groups"]:
            return 0
        print("Single settlement worker. Earliest dispatch", RESET.isoformat(), flush=True)
        while (wait := RESET.timestamp() - time.time()) > 0:
            time.sleep(min(wait, 120))
        groups, configs, allowed, ledger, pending = inspect()
        if not pending["groups"]:
            return 0
        # One gate across both Tinker runs. The separate player already owns its own limiter.
        limits = {MONITOR: ModelLimits(rpm=5, max_concurrency=1)}
        with SettlementClient(allowed, ledger=ledger, limits=limits,
                              retry=s.RetryPolicy(max_retries=20, timeout_s=180)) as client:
            outcomes = s.run_study2(groups, configs, client=client, ledger=ledger, out_dir=s.DEFAULT_OUT_DIR,
                                    groups_path=s.DEFAULT_GROUPS, argv=ARGS, progress=lambda x: print(x, flush=True))
        print(outcomes, flush=True)
        _, pending = audit(groups, configs)
        print("Outstanding", dict(pending), flush=True)
        return 2 if any(pending.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
