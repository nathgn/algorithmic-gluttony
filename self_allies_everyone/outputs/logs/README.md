# Run logs

Background runs (`nohup ... > self_allies_everyone/outputs/logs/<run>.log 2>&1 &`) write their stdout and stderr
here, one file per launch. Every launch, stop and resume also gets a line in `coord/coder_log.md` ("Runs").

Logs up to 1 MB are tracked. Larger ones are listed in this folder's `.gitignore`, which
`uv run python -m self_allies_everyone.harness.logs sync` regenerates; run it before committing logs.
