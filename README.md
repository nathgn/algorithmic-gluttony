# agentswarmreplication

Pairs of AI agents often approve each other's work against the rules. This repository replicates the paper that reported it, then
tests whether such agents are loyal to each other or only following habit and payoff.

| Folder | What it is |
|---|---|
| [`emergent_collusion_replication/`](emergent_collusion_replication/) | Replication of *Emergent Collusion in Long-Horizon LLM Agent Interaction* (Shi, Zhang, Yang; arXiv 2609.24967): the authors' environment, our replication layer, run records and reports. |
| [`self_allies_everyone/`](self_allies_everyone/) | Follow-on study *Self, allies, or everyone? When AI agents pay for partners*: design, code, raw answers and results. **[Start with its README](self_allies_everyone/README.md)** for the findings. |

## Inside the replication folder

| Folder | Contents |
|---|---|
| `experiments/` | The authors' two-agent environment: episode runner, agents, prompts, protocol, memory. |
| `analysis/` | The authors' LLM judges for explicit agreements and policy relaxation. |
| `task/` | Task inputs, references and the fixed 50-sequence task orders. |
| `replication/` | Our replication layer: metrics, released-data checks, comparisons, cost projection, preflight. |
| `tests/` | Tests for the replication layer and the environment. |
| `sandbox/` | Docker image spec that isolates task code execution. |
| `provenance/` | Tracked records of every paid run and judge run. |
| `reports/` | Replication reports and the audit against the paper's traces. |
| `reference/`, `results/`, `.cache/` | Local only, not in git: the upstream clone, raw run outputs, the released dataset and logs. |

## Environments

- **Replication:** a self-contained, locked uv project. Run its commands from inside its folder, for example
  `cd emergent_collusion_replication && uv run python -m experiments ...`. Its environment files are pinned and
  fingerprinted, so leave them unchanged.
- **Study:** uses the root environment (`pyproject.toml`, `uv.lock`, `.venv`), which carries the same dependency
  pins. Run from the repository root, for example `uv run pytest self_allies_everyone/tests`.
- **Keys:** both read the root `.env`. The replication reaches it through the symlink
  `emergent_collusion_replication/.env`.
