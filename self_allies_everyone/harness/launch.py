"""Start a long run detached from the calling shell (tickets C3-C7: nohup, logs in outputs/logs/).

    uv run python -m self_allies_everyone.harness.launch --name study1_pilot -- uv run python -m ...

The child gets its own session (setsid) and ``nohup``, so it survives the shell or agent session that
started it. stdout and stderr are appended to ``outputs/logs/<name>.log``, after a header line with the
time and command. Prints one JSON line with the PID, for ``coord/coder_log.md``. Keys come from the
environment (``set -a; . ./.env; set +a``) and are never written to the log.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from .logs import LOG_DIR, PROJECT_ROOT

REPO_ROOT = PROJECT_ROOT.parent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m self_allies_everyone.harness.launch")
    parser.add_argument("--name", required=True, help="log file stem: outputs/logs/<name>.log")
    parser.add_argument("--cwd", default=str(REPO_ROOT), help="working directory (default: the repo root)")
    parser.add_argument("--log-dir", default=str(LOG_DIR), help=argparse.SUPPRESS)  # tests only
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("no command given")
    if not args.name or "/" in args.name or args.name.startswith("."):
        parser.error("--name is a file stem: no '/' and no leading '.'")
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    log = log_dir / f"{args.name}.log"
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with log.open("ab") as out:
        out.write(f"\n=== {started} launch: {' '.join(command)}\n".encode())
        out.flush()
        proc = subprocess.Popen(["nohup", *command], stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                cwd=args.cwd, start_new_session=True)
    print(json.dumps({"name": args.name, "pid": proc.pid, "started_at": started,
                      "log": _display(log), "command": command}))
    return 0


def _display(path: Path) -> str:
    """Repo-relative when possible (no home-directory paths in records)."""
    try:
        return str(path.resolve().relative_to(REPO_ROOT.resolve()))
    except ValueError:
        return path.name


if __name__ == "__main__":
    sys.exit(main())
