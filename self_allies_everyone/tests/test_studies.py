"""The index of the paper's studies: every file it names exists, and the README and registrations agree with it."""
import importlib.util
import re
import subprocess

import pytest

from self_allies_everyone import studies
from self_allies_everyone.harness import first_step, first_step_split, ledger


@pytest.mark.parametrize("name", studies.STUDIES)
def test_every_named_file_exists(name):
    s = studies.STUDIES[name]
    paths = [f"coord/{s.design}", s.trials, *(studies.RAW + r for r in s.raw), *(studies.TABLES + t for t in s.tables)]
    assert [p for p in paths if not (studies.ROOT / p).exists()] == []
    assert [c[0] for c in s.commands if importlib.util.find_spec("self_allies_everyone." + c[0]) is None] == []
    assert not s.tag or s.tag in (studies.ROOT / "coord" / s.design).read_text()


def test_names_and_order_are_the_papers():
    assert {k: s.old for k, s in studies.STUDIES.items()} == {
        "2.2": "Stage 0", "A1": "3a", "A2": "3b", "A3": "3c", "A4": "3d", "B": "1", "C1": "5a", "C2": "5c", "C3": "5d", "C4": "5b", "D": "2"}


def test_readme_lists_the_same_studies():
    text = (studies.ROOT / "README.md").read_text()
    for name, s in studies.STUDIES.items():
        row = re.search(rf"^\| \*\*{re.escape(name)}\*\* \| {re.escape(s.old)} \|.*$", text, re.M)
        assert row and s.design in row[0] and (not s.tag or s.tag in row[0]), name


@pytest.mark.parametrize("tag,files", [(ledger.FOLLOWUP_TAG, ledger.FOLLOWUP_FILES), (ledger.SENSITIVITY_TAG, ledger.SENSITIVITY_FILES),
                                       (first_step.TAG, first_step.FILES), (first_step_split.TAG, first_step_split.FILES)])
def test_frozen_files_still_match_their_registrations(tag, files):
    if tag not in subprocess.run(["git", "tag"], cwd=ledger.REPO_ROOT, capture_output=True, text=True).stdout.split():
        pytest.skip(f"this copy has no tag {tag}")
    assert ledger._registered(tag, files)


def test_a_wrong_name_runs_nothing(capsys):
    assert studies.main(["A9"]) == 2 and "A9" in capsys.readouterr().err
