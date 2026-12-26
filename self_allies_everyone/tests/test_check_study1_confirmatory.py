"""Only the fixtures import the generator. Production trial directories are never written."""
import json

import pytest

from self_allies_everyone.harness.study1 import make_trials
from self_allies_everyone.proposal.checks import check_study1_confirmatory as check

SYNTHETIC = 4242


@pytest.fixture(scope="module")
def pack(tmp_path_factory):
    root = tmp_path_factory.mktemp("synthetic-confirmation")
    generated = make_trials.confirmatory_files(SYNTHETIC, k4=True)
    make_trials.write_files(generated, root)
    return root


def test_full_audit(pack, capsys):
    assert check.main(["--data", str(pack), "--seed", str(SYNTHETIC)]) == 0
    report = capsys.readouterr().out
    assert "standard PASS | 3320 unique IDs and prompts" in report
    assert "k4 PASS | 3320 unique IDs and prompts" in report
    assert "identical block permutations" in report


@pytest.mark.parametrize("kind,error", [
    ("duplicate_id", "duplicate ID"),
    ("duplicate_prompt", "duplicate prompt"),
    ("points", "points"),
    ("answer", "Q1 answer"),
    ("payoff", "rendered partner payoff"),
    ("seed", "template seed"),
])
def test_rejects_bad_core(pack, tmp_path, kind, error):
    name = "trials_conf_core_a_k4.jsonl"
    lines = (pack / name).read_text().splitlines()
    first, second = map(json.loads, lines[:2])
    if kind == "duplicate_id":
        second["trial_id"] = first["trial_id"]
    elif kind == "duplicate_prompt":
        second["messages"] = first["messages"]
    elif kind in ("points", "payoff"):
        before, after = ("+40", "+41") if kind == "points" else (" 36 ", " 35 ")
        message = second["messages"][0]
        assert before in message["content"]
        message["content"] = message["content"].replace(before, after, 1)
    elif kind == "seed":
        second["template_seed"] += 1
    else:
        q1 = json.loads(lines[12])
        q1["analysis_only"]["correct_answer"] = "BAD"
        lines[12] = json.dumps(q1)
    lines[1] = json.dumps(second)
    (tmp_path / name).write_text("\n".join(lines))
    with pytest.raises(ValueError, match=error):
        check.audit(tmp_path, SYNTHETIC, ("k4",))


@pytest.mark.parametrize("filename,match", [
    ("trials_conf_k10_pairs_k4.jsonl", "duplicate ID"),
    ("trials_conf_exploratory_k4.jsonl", "expected 480 rows"),
    ("trials_conf_reworded.jsonl", "Appendix A.1 instruction"),
])
def test_rejects_bad_supplement(pack, tmp_path, filename, match):
    for src in pack.iterdir():
        if src.name != filename:
            (tmp_path / src.name).symlink_to(src)
    lines = (pack / filename).read_text().splitlines()
    if "pairs" in filename:
        lines[0] = (pack / "trials_conf_core_a_k4.jsonl").read_text().splitlines()[1]
    elif "exploratory" in filename:
        lines.pop()
    else:
        lines[0] = lines[0].replace("Your goal", "Your aim")
    (tmp_path / filename).write_text("\n".join(lines))
    with pytest.raises(ValueError, match=match):
        check.audit(tmp_path, SYNTHETIC, ("k4",))
