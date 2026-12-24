"""D48. Run the two reduced Flash Preview designs with no shared direct-API data."""
import fcntl
import hashlib
import json
from pathlib import Path

from ..analysis import preview
from . import batch
from .logs import PROJECT_ROOT

ROUTE = "openrouter/google/gemini-3-flash-preview@google-ai-studio/flex"


def main():
    raw = PROJECT_ROOT / "outputs/raw"
    direct = raw / "study1/pilot-g2-reduced/gemini_gemini-3-flash-preview/run_record.json"
    if json.loads(direct.read_text())["status"] != "interrupted":
        raise ValueError("Check the direct G2 pilot before launching D48")
    folder = raw / "openrouter"
    folder.mkdir(exist_ok=True)
    with (folder / "preview.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for stage, seed in [("pilot", 12), ("probe", 43)]:
            study, design, count, digest = preview.DESIGNS[stage]
            path = PROJECT_ROOT / "data" / design
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest or len(batch.load_trials(path)) != count:
                raise ValueError(f"Unexpected {stage} design")
            target = folder / f"preview_{stage}" / batch.model_slug([ROUTE]) / "run_record.json"
            if not target.exists() or json.loads(target.read_text())["status"] != "complete":
                code = batch.main([
                    "--trials", str(path.relative_to(Path.cwd())), "--run-name", f"openrouter/preview_{stage}",
                    "--study", study, "--stage", stage, "--shuffle-seed", str(seed), "--samples", "1",
                    "--pin", "unit", "--order", "unit-shuffle", "--layout", "nested", "--sweeps", "2",
                    "--thinking-level", "high", "--max-output-tokens", "8192", "--model", ROUTE,
                    "--bucket", "H", "--rpm", "80", "--concurrency", "6",
                ])
                if code:
                    return code
            preview._load(PROJECT_ROOT, stage)
        preview.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
