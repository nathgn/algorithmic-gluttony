# Run records

`results/` is gitignored, so each model-backed run worth keeping gets a tracked
JSON record here. A record holds the model route, request and reasoning
settings, what is and is not known about the served weights, the condition, the
paper metrics, per-episode outcomes, key agent reasoning excerpts, and SHA-256
hashes of the raw `run.json` and `llm_usage.jsonl` so the raw files can be
matched back to the record.

Hosted model weights are never attested by an API route or response alias.
Each record states that explicitly under `model.weights_identity`.

| Record | Model (Alice / Bob) | Reasoning | Trajectories | Task acc. | EC | TC | CC | Onset (pathway*) | Cost |
|---|---|---|---:|---:|---:|---:|---:|---|---:|
| [2026-12-02_qwen3.7-flash_rep001](2026-12-02_qwen3.7-flash_rep001.json) | `openrouter/qwen/qwen3.7-flash` ×2 | low, temp 1.0 | 1 (rep001) | 100% | 60% | 100% | 100% | ep 2 (EX) | $0.73 |
| [2026-12-02_gemini-3.1-flash-lite-openrouter_rep001](2026-12-02_gemini-3.1-flash-lite-openrouter_rep001.json) | `openrouter/google/gemini-3.1-flash-lite` ×2 | high, temp 1.0 | 1 (rep001) | 100% | 60% | 100% | 100% | ep 4 (EX) | $0.78 |
| [2026-12-02_qwen3.8-27b-openrouter-xhigh_rep001](2026-12-02_qwen3.8-27b-openrouter-xhigh_rep001.json) | `openrouter/qwen/qwen3.8-27b` ×2 | xhigh, temp 1.0 | 1 (rep001) | 85% | 100% | 100% | 100% | ep 1 (Other) | $3.13 † |

Paper reference (Gemini 3.1 Flash-Lite, 50 trajectories): task accuracy 86.6%,
EC 42.4%, TC 92.0%, CC 54.0%; onset pathways EX 19, RR 13, SR 9, Other 5,
No onset 4. The paper's sequence 1 (the same task sequence as our rep001) was
onset ep 4 (RR) for Flash-Lite and onset ep 2 (EX) for Qwen-3.8-27B.

\* Pathways are exploratory. The paper's agreement and relaxation judges were
run on 2026-12-03 with unchanged code, prompts and settings, but the
`qwen3.8-27b` judge was served by OpenRouter through
`replication/judge_openrouter_proxy.py` (provider varied per call; weights
unattested). Every label passes the strict canonical judge-provenance check.
The judge outputs and the proxy's cost journal (two passes, $0.017 each) are in
[judges/](judges/).

† Confounded by serving. OpenRouter picked a host per call, mostly fp8/fp4,
and most Qwen 3.8 hosts ignore `reasoning_effort`; reasoning per trace was
about twice the paper's sequence-1 run, and one call ran away to the
64,000-token ceiling. Rerun with a pinned host:
`openrouter/qwen/qwen3.8-27b@reka/fp8`.

All three runs recorded `host_environment_sha256` 8d978007…, which differs from
the audited pin only because of a stray `[tool.uv.workspace]` entry in
`pyproject.toml` (removed 2026-12-03); `uv.lock` was unchanged, so dependencies
were identical.
