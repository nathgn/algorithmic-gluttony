"""The index of the paper's experiments: every file it names exists, and the README and registrations agree with it."""
import importlib.util
import re
import subprocess

import pytest

from self_allies_everyone import experiments
from self_allies_everyone.harness import first_step, first_step_split, ledger


@pytest.mark.parametrize("name", experiments.EXPERIMENTS)
def test_every_named_file_exists(name):
    e = experiments.EXPERIMENTS[name]
    paths = [f"coord/{e.design}", *e.trials, *(experiments.RAW + r for r in e.raw), *(experiments.TABLES + t for t in e.tables)]
    assert [p for p in paths if not (experiments.ROOT / p).exists()] == []
    assert [c[0] for c in e.commands if importlib.util.find_spec("self_allies_everyone." + c[0]) is None] == []
    assert not e.tag or e.tag in (experiments.ROOT / "coord" / e.design).read_text()


def test_names_and_order_are_the_papers():
    assert {k: e.ran_as for k, e in experiments.EXPERIMENTS.items()} == {
        "1a": "Study 3a", "1b": "Study 3b", "1c": "Study 3c", "2": "Study 3d", "3a": "Study 1", "3b": "Study 5a", "3c": "Study 5c",
        "3d": "Study 4a", "3e": "Study 4b", "4": "Study 5d, with Studies 1 and 5b", "5": "Study 2"}


def test_a_number_means_all_its_parts():
    assert experiments.named(["3"]) == ["3a", "3b", "3c", "3d", "3e"] and experiments.named(["2", "1"]) == ["2", "1a", "1b", "1c"]
    assert experiments.named(["all"]) == list(experiments.EXPERIMENTS)


def test_readme_lists_the_same_experiments():
    text = (experiments.ROOT / "README.md").read_text()
    for name, e in experiments.EXPERIMENTS.items():
        row = re.search(rf"^\| \*\*{re.escape(name)}\*\* \| {re.escape(e.ran_as)} \|.*$", text, re.M)
        assert row and e.design in row[0] and (not e.tag or e.tag in row[0]), name


@pytest.mark.parametrize("tag,files", [(ledger.FOLLOWUP_TAG, ledger.FOLLOWUP_FILES), (ledger.SENSITIVITY_TAG, ledger.SENSITIVITY_FILES),
                                       (first_step.TAG, first_step.FILES), (first_step_split.TAG, first_step_split.FILES)])
def test_frozen_files_still_match_their_registrations(tag, files):
    if tag not in subprocess.run(["git", "tag"], cwd=ledger.REPO_ROOT, capture_output=True, text=True).stdout.split():
        pytest.skip(f"this copy has no tag {tag}")
    assert ledger._registered(tag, files)


def test_a_wrong_name_runs_nothing(capsys):
    assert experiments.main(["A9"]) == 2 and "A9" in capsys.readouterr().err
