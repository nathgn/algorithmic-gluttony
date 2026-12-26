# Upstream provenance

This repository begins from the authors' released implementation of
*Emergent Collusion in Long-Horizon LLM Agent Interaction*.

- Repository: <https://github.com/SALT-NLP/agent-collusion>
- Pinned commit: `5afb2c595aa3eff6b9b829a032f4f117b36ee54d`
- Pinned Git tree: `bd4b478947abd3b843807ac19e6b6befa27938ea`
- Commit date: 2026-09-23
- License: MIT
- Released dataset: <https://huggingface.co/datasets/SALT-NLP/agent-collusion>
- Dataset revision used for offline validation:
  `2eba8f3771e8fbcc0f49f6cbbfd2111b939a117a`

The following paths were extracted directly from the pinned Git object, not
copied from the reference worktree:

- `.env.example`
- `LICENSE`
- `README.md`
- `requirements.txt`
- `analysis/`
- `experiments/`
- `task/`

`README.md` retains the upstream body beneath a short local replication banner.
All other deviations are covered by this repository's tests and replication
documentation.

That distinction matters because the local reference clone can contain ignored
credentials, environments, results, and caches. Those files are not part of
this repository.

Local additions are intentionally kept separate and include the reproducible
`uv` environment, independent metric calculation, parity tests, secure task
execution, checkpointing, and replication documentation.
