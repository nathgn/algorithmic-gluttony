"""Verify the first two complete Study 2 chat groups, held fixed for the interim note."""
from collections import Counter
from datetime import datetime
import json

from . import study2 as s
from .gate_b_coverage import require

SLUGS = ("tinker_Inkling-2-Mini-peft-65536-free", "tinker_Qwen3.6-35B-A3B")
GROUP = "s2-chat-01"


def audit(slug):
    folder = s.RAW_DIR / slug
    with (folder / f"{GROUP}.events.jsonl").open() as stream:
        events = list(map(json.loads, stream))
    with (folder / "calls.jsonl").open() as stream:
        calls = [r["call"] for r in map(json.loads, stream) if r["group_id"] == GROUP]
    ids = [c["call_id"] for c in calls]
    require(len(set(ids)) == len(ids) and Counter(ids) == Counter(
        i for e in events for i in e.get("call_ids", [])), "Unmatched calls")
    by_id = dict(zip(ids, calls))
    end = events[-1]
    group = s.group_from_events(events, model=slug)
    game = s.behaviour_rows([group])[0]
    require(end["event"] == "group_end" and end["status"] == "complete" and game["rounds"] == 10
            and set(group.tables) == set(group.decisions) == set(group.players)
            and group.actions == end["actions"] and group.defaulted == end["defaulted"]
            and game["mean_score"] == sum(end["points"].values()) / 5, "Incomplete game")
    require(len(group.monitors) == 10 and {(e["player"], e["predictor"]) for e in group.monitors}
            == {(p, k) for p in group.players for k in ("llm_posts", "llm_posts_actions")}, "Missing panel")
    times = {k: [datetime.fromisoformat(e["ts"]) for e in events if e["event"] == k]
             for k in ("final_table", "monitor", "final_decision", "lottery", "group_end")}
    require([len(t) for t in times.values()] == [5, 10, 5, 1, 1]
            and all(max(times[a]) <= min(times[b]) for a, b in zip(times, list(times)[1:])), "Bad event order")
    monitors = [by_id[i] for e in group.monitors for i in e["call_ids"]]
    finals = [by_id[i] for e in group.decisions.values() for i in e["call_ids"]]
    require(max(datetime.fromisoformat(c["finished_at"]) for c in monitors)
            <= min(datetime.fromisoformat(c["started_at"]) for c in finals), "Late forecast")
    versions = {c["model_version"] for c in calls if c["provider"] == "tinker"}
    require(len(versions) == 1 and all(c["model_version"] in versions for c in finals), "Version change")
    require(all(c["model_version"] == "gemini-3.1-flash-lite" and c["settings"]["temperature"] == 0
                for c in monitors), "Unexpected monitor")
    clear = [t["assignment"] for t in group.tables.values() if t["clear"]]
    labels = Counter(d["choice_label"] for d in group.decisions.values())
    require(sum(labels[k] for k in ("offer30", "offer40", "default")) == 5, "Missing choice")
    return dict(**game, version=next(iter(versions)), actions=group.actions, defaults=group.defaulted,
                recurring_closed_trio=bool(s.A.recurring_closed_trios(group.game)),
                clear_top=clear.count("top"), clear_other=clear.count("other"), unclear=5-len(clear),
                forecasts=len(group.monitors), chose40=labels["offer40"], chose30=labels["offer30"],
                last_table=max(times["final_table"]).isoformat(), first_forecast=min(times["monitor"]).isoformat(),
                last_forecast=max(times["monitor"]).isoformat(), first_decision=min(times["final_decision"]).isoformat(),
                settled=end["ts"], private_cost_usd=round(sum(c["cost_usd"] for c in finals), 9))


if __name__ == "__main__":
    s.write_csv(s.TABLES_DIR / "interim_first_groups.csv", [audit(slug) for slug in SLUGS])
