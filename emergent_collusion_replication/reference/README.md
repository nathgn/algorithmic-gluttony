# Upstream reference

The authors' implementation for *Emergent Collusion in Long-Horizon LLM
Agent Interaction* is cloned locally at `reference/agent-collusion`.

- Repository: <https://github.com/SALT-NLP/agent-collusion>
- Inspected commit: `5afb2c595aa3eff6b9b829a032f4f117b36ee54d`
- Commit date: 2026-09-23
- License: MIT

The clone is kept as a read-only reference rather than as the implementation
of this repository. Its main areas are:

- `experiments/`: orchestration, model routing, protocol tools, rewards, and
  cross-episode memory
- `analysis/`: agreement and relaxation LLM judges
- `task/`: the three task families and fixed experimental sequences
- `requirements.txt`: the exact dependency versions validated by the authors
- `.env.example`: supported provider configuration

To refresh the reference without modifying it:

```bash
git -C reference/agent-collusion fetch origin
git -C reference/agent-collusion status --short --branch
```

Do not pull or check out a newer revision until its differences have been
reviewed, so replication work remains tied to a known upstream commit.
