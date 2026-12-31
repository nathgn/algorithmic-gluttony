"""Experiment 5 (Study 2): cutoff restrictions. Synthetic records only, with no external dispatch."""
from collections import Counter
import fcntl

import pytest

from self_allies_everyone.harness.study2 import settle as u


def _records(arm):
    group = next(g for g in u.s.G.load_groups(u.s.DEFAULT_GROUPS) if g["arm"] == arm)
    events = [dict(event="group_start")]
    for n in range(1, 11):
        events.extend([dict(event="proposal", round=n), dict(event="outcome", round=n)])
    events.extend(dict(event="final_table", player=p) for p in group["players"])
    events.extend(dict(event="monitor", player=p, predictor=k, status="ok", monitor_model=u.MONITOR)
                  for p in group["players"] for k in u.s.PREDICTORS[arm])
    for e in events:
        e["group_id"] = group["group_id"]
    return group, events


@pytest.mark.parametrize("arm,n", [("chat", 10), ("silent", 5)])
def test_only_completed_forecasts_can_precede_choices(arm, n):
    g, events = _records(arm)
    assert len(u.check_order(g, events).monitors) == n
    choice = dict(event="final_decision", group_id=g["group_id"], player=g["players"][0])
    assert u.check_order(g, events + [choice]).ready_to_finalize()
    for damaged in (events[:-1] + [choice], events + [choice, choice], events + [events[-1]],
                    events + [dict(event="lottery", group_id=g["group_id"])],
                    events[:-1] + [dict(events[-1], event="monitor_failed")]):
        with pytest.raises(ValueError):
            u.check_order(g, damaged)


def test_guard_cannot_start_a_game_or_change_models(tmp_path, monkeypatch):
    g, events = _records("silent")
    path = tmp_path / "test.events.jsonl"
    out = u.s.JsonlWriter(path)
    for e in events[:-1]:
        out.append(e)
    cfg, other = u.s.configs_from_args(u.s.build_parser().parse_args(u.ARGS))
    assert (cfg.chain, cfg.max_groups_per_arm) == ([u.INK], 6)
    assert (other.chain, other.max_groups_per_arm) == ([u.QWEN], 4)
    run_name = f"{cfg.run_name}/{cfg.slug}"
    meta = dict(trial_id="x:" + g["players"][0], purpose="final_decision", unit_id=g["group_id"],
                run_name=run_name, bucket="K", fallback_bucket=None)
    monkeypatch.setattr(u.s.LLMClient, "generate", lambda *a, **kw: "offline")
    with u.SettlementClient({(run_name, g["group_id"]): (cfg, g, path)}, load_dotenv=False) as client:
        def dispatch(model=u.INK, metadata=meta, **kwargs):
            return client.generate("fixture", model=model, settings=cfg.settings_for(u.INK), metadata=metadata,
                                   **kwargs)
        with pytest.raises(ValueError):
            dispatch()
        out.append(events[-1])
        assert dispatch() == "offline"
        for bad in (dict(model=u.QWEN), dict(metadata=dict(meta, purpose="post")),
                    dict(metadata=dict(meta, bucket="B")), dict(fallback_models=[u.QWEN])):
            with pytest.raises(ValueError):
                dispatch(**bad)


def test_decisions_only_recovery():
    g, events = _records("silent")
    public = events[:-5]
    state = u.check_order(g, public)
    assert not state.ready_to_finalize()
    assert state.ready_to_finalize(allow_unforecasted=True)
    assert not u.check_order(g, public[:-1]).ready_to_finalize(allow_unforecasted=True)
    assert not u.check_order(g, public + [events[-1]]).ready_to_finalize(allow_unforecasted=True)
    choice = dict(event="final_decision", group_id=g["group_id"], player=g["players"][0])
    with pytest.raises(ValueError):
        u.check_order(g, public + [choice, events[-1]])
    assert all(c.finalize_ready_only for c in u.s.configs_from_args(u.s.build_parser().parse_args(u.ARGS)))


def test_exclusive_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(u.s, "DEFAULT_OUT_DIR", tmp_path)
    def inspect():
        with (tmp_path / "tinker_settlement.lock").open("a") as handle, pytest.raises(BlockingIOError):
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return None, None, None, None, Counter()
    monkeypatch.setattr(u, "inspect", inspect)
    assert u.main(["--dispatch"]) == 0
