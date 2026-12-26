"""D28 sequencing must not consume a second quota or bypass a stopped pilot."""
import pytest

from self_allies_everyone.harness import gemini_probe as queue


@pytest.mark.parametrize("slot", ["g1", "g2"])
def test_probe_only_after_matching_live_pilot(slot):
    model, stage, filename, count, seed, _ = queue.DESIGNS[slot]
    record = {"status": "running", "model": {"requested": model}, "dry_run": False, "study": "S1",
              "trials": {"samples_planned": count}, "counts": {"samples_recorded": count},
              "run_name": f"study1/{stage}/{queue.batch.model_slug([model])}"}
    assert not queue.ready(record, slot)
    assert queue.ready(dict(record, status="complete"), slot)
    with pytest.raises(RuntimeError):
        queue.ready(dict(record, status="aborted"), slot)
    with pytest.raises(ValueError):
        queue.ready(dict(record, dry_run=True), slot)
    with pytest.raises(RuntimeError):
        queue.ready(dict(record, status="complete", counts={"samples_recorded": 2}), slot)
    args = queue.arguments(slot)
    assert args.count("--model") == 1 and args[-1] == model and args[1].endswith(filename)
    assert args[args.index("--shuffle-seed")+1] == str(seed)
    assert "tinker" not in " ".join(args)
