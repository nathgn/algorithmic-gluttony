"""harness.launch: detached start, header line, output appended to the log."""

from __future__ import annotations

import json
import sys
import time

import pytest

from self_allies_everyone.harness import launch


def _wait_for(path, text, timeout=20.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if path.exists() and text in path.read_text():
            return True
        time.sleep(0.1)
    return False


def test_launch_detaches_and_appends_to_the_log(tmp_path, capsys):
    code = launch.main(["--name", "unit", "--log-dir", str(tmp_path), "--cwd", str(tmp_path), "--",
                        sys.executable, "-c", "print('hello from the child')"])
    assert code == 0
    info = json.loads(capsys.readouterr().out)
    assert info["name"] == "unit" and isinstance(info["pid"], int)
    assert info["command"][-1] == "print('hello from the child')"
    assert "/Users/" not in info["log"] and not info["log"].startswith("/")
    log = tmp_path / "unit.log"
    assert _wait_for(log, "hello from the child")
    text = log.read_text()
    assert "=== " in text and " launch: " in text
    # A second launch appends a new header rather than truncating.
    launch.main(["--name", "unit", "--log-dir", str(tmp_path), "--cwd", str(tmp_path), "--",
                 sys.executable, "-c", "print('second')"])
    capsys.readouterr()
    assert _wait_for(log, "second")
    assert log.read_text().count(" launch: ") == 2 and "hello from the child" in log.read_text()


@pytest.mark.parametrize("name", ["../escape", "a/b", ".hidden"])
def test_launch_refuses_names_that_are_not_file_stems(tmp_path, name):
    with pytest.raises(SystemExit):
        launch.main(["--name", name, "--log-dir", str(tmp_path), "--", sys.executable, "-c", "pass"])


def test_launch_needs_a_command(tmp_path):
    with pytest.raises(SystemExit):
        launch.main(["--name", "x", "--log-dir", str(tmp_path), "--"])
