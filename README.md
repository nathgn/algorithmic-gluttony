# agentswarmreplication

When two AI agents review each other's work, what makes one approve work that the rules say to reject? This repository checks the
published games of a paper on that question, then runs new experiments.

| Folder | What it is |
|---|---|
| [`self_allies_everyone/`](self_allies_everyone/) | The experiments behind *How Does Past Feedback Affect AI Agents' Willingness to Approve Work in Violation of the Rules?*: design, code, raw answers and results for Studies A1 to A4, B, C1 to C4 and D. **[Start with its README](self_allies_everyone/README.md).** |
| [`emergent_collusion_replication/`](emergent_collusion_replication/) | The game these studies build on, from *Emergent Collusion in Long-Horizon LLM Agent Interaction* (Shi, Zhang, Yang; [arXiv 2609.24967](https://arxiv.org/abs/2609.24967)): the authors' code, plus our layer that checks their published data. Section 2.2 and Studies A1 to A4 use it. |

## Inside the replication folder

| Folder | Contents |
|---|---|
| `experiments/` | The authors' two-agent game: episodes, agents, prompts, protocol, memory. |
| `analysis/` | The authors' LLM judges for explicit agreements and policy relaxation. |
| `task/` | Task inputs, references and the fixed 50-sequence task orders. |
| `replication/` | Our layer: metrics, the paper's tables recomputed from the released data, comparisons, live-run commands, cost projection, preflight. |
| `paper_tables/` | The paper's tables and figures as recomputed, with each printed number beside ours. |
| `tests/` | Tests for our layer and the game. |
| `sandbox/` | Docker image that isolates the code agents run. |
| `provenance/` | Hashes of the prompts. |
| `reference/`, `results/`, `.cache/` | Local only: the upstream clone, raw run outputs and the released dataset. |

## Environments

- **Experiments:** use the root environment (`pyproject.toml`, `uv.lock`). Run from the repository root, for example
  `uv run --frozen python -m self_allies_everyone.studies`.
- **Replication:** a separate, locked uv project. Run its commands from inside its folder, for example
  `cd emergent_collusion_replication && uv run python -m experiments ...`. Its environment files are pinned and
  fingerprinted, so leave them unchanged.
- **Keys:** both read the root `.env`. The replication reaches it through the symlink `emergent_collusion_replication/.env`.
