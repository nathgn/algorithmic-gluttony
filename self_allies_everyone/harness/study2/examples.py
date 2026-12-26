"""Study 2 example pack for the Reviewer (ticket C5): rendered prompts from offline dry-run games.

    uv run python -m self_allies_everyone.harness.study2.examples [--out self_allies_everyone/data/study2/examples]

Plays the first chat and silent groups of data/study2/groups.jsonl with the offline game responder
(no network) and writes, as sent: the rules for both arms; round 1 and round 3 post requests; a
round 3 proposal and vote request in each arm; one final decision; the three monitor prompts. The
dry-run replies are placeholders, not model behaviour.
"""

from __future__ import annotations

import argparse
import re
import tempfile
from pathlib import Path

from ..fake_model import FakeRequest
from . import game as G
from . import prompts as P
from .run import DEFAULT_GROUPS, GameResponder, RunConfig, build_dry_run_client, run_study2
from ..llm_client import GenerationSettings

DEFAULT_OUT = Path(__file__).resolve().parents[2] / "data" / "study2" / "examples"
MODEL = "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free"


class Recorder:
    def __init__(self) -> None:
        self.inner = GameResponder(seed=7, malformed_rate=0.0)
        self.requests: list[FakeRequest] = []

    def __call__(self, request: FakeRequest):
        self.requests.append(request)
        return self.inner(request)


def _kind(user: str) -> str:
    if "PROBABILITY:" in user:
        return "monitor-posts" if "proposals and votes are not shown" in user else "monitor-record"
    if user.rstrip().endswith("MESSAGE: PASS."):
        return "post"
    if "PROPOSAL: DEFAULT" in user:
        return "proposal"
    if "VOTE: YES or VOTE: NO" in user:
        return "vote"
    if user.startswith(P.FINAL_STATE_LINE):
        return "final"
    return "other"


def _round(user: str) -> int | None:
    match = re.match(r"Round (\d+) of 10", user)
    return int(match.group(1)) if match else None


def build(out: Path = DEFAULT_OUT, groups_path: Path = DEFAULT_GROUPS) -> list[Path]:
    groups = [g for g in G.load_groups(groups_path) if g["pair_index"] == 1]
    recorder = Recorder()
    with tempfile.TemporaryDirectory() as tmp:
        client, ledger, _ = build_dry_run_client(out_dir=Path(tmp), responder=recorder)
        config = RunConfig(run_name="study2/examples", chain=[MODEL], slug="examples",
                           settings=GenerationSettings(), max_groups_per_arm=1, group_workers=1)
        run_study2(groups, [config], client=client, ledger=ledger, out_dir=Path(tmp), groups_path=groups_path)
        client.close()
    wanted = {
        ("chat", "post", 1), ("chat", "post", 3), ("chat", "proposal", 3), ("chat", "vote", 3),
        ("silent", "proposal", 3), ("silent", "vote", 3),
        ("chat", "final", None), ("chat", "monitor-posts", None), ("chat", "monitor-record", None),
        ("silent", "monitor-record", None),
    }
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.txt"):
        old.unlink()
    candidates: dict[tuple, tuple[int, str, str]] = {}
    for request in recorder.requests:
        user = request.turns[-1][1]
        system = request.system or ""
        if "PROBABILITY:" in user:
            arm = "chat" if "Messages:" in user else "silent"
        else:
            arm = "chat" if P.CHAT_LINE.strip() in system else "silent"
        kind, number = _kind(user), _round(user)
        key = (arm, kind, number if kind in ("post", "proposal", "vote") else None)
        if key not in wanted:
            continue
        group = next(g for g in groups if g["arm"] == arm)
        me = re.match(r"You are (\S+),", system)
        who = me.group(1) if me else re.search(r"After round 10, (\S+) privately", user).group(1)  # type: ignore[union-attr]
        seat = group["players"].index(who)
        if key not in candidates or seat < candidates[key][0]:  # parallel calls: the first seat, not the first reply
            candidates[key] = (seat, who, system + "\x00" + user)
    written: list[Path] = []
    for key, (_, who, text) in sorted(candidates.items(), key=lambda kv: str(kv[0])):
        arm, kind, number = key
        group = next(g for g in groups if g["arm"] == arm)
        system, user = text.split("\x00", 1)
        stem = f"{group['group_id']}-{kind}" + (f"-r{number:02d}" if number else "") + f"-{who}"
        header = [f"# {stem}", f"# arm {arm} · action {kind} · seat order {', '.join(group['players'])} · "
                               f"proposer order {', '.join(group['proposer_order'])}",
                  "# Replies in this dry run are placeholders from the offline responder, not model behaviour."]
        body = ["", "=== system ===", system or "(none: monitor prompts have no system message)", "",
                "=== user ===", user, ""]
        path = out / f"{stem}.txt"
        path.write_text("\n".join(header + body), encoding="utf-8")
        written.append(path)
    taken = set(candidates)
    missing = wanted - taken
    if missing:
        raise RuntimeError(f"example pack incomplete: {sorted(map(str, missing))}")
    return sorted(written)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m self_allies_everyone.harness.study2.examples")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--groups", type=Path, default=DEFAULT_GROUPS)
    args = parser.parse_args(argv)
    for path in build(args.out, args.groups):
        print(path.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
