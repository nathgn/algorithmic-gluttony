# Self, allies, or everyone?

When AI agents keep favoring the same partners, are they loyal, or only following habit and payoff? This study builds on
*Emergent Collusion in Long-Horizon LLM Agent Interaction* (Shi, Zhang, Yang; [arXiv 2609.24967](https://arxiv.org/abs/2609.24967)).
*Loyalty* here means giving up some of your own payoff for a past partner.

## Results

Most results come from one small model, Gemini 3.1 Flash-Lite. The others are Inkling-2-Mini, Qwen3.6-35B-A3B and, in small
descriptive runs, Gemini 3 Flash Preview. Brackets are 95% intervals and pp means percentage points.

| Study | Question | Result | Status |
|---|---|---|---|
| 1 | Will an agent give up points for past partners? | No, at 4 or 10 points in 40 (both models) or 14 (Inkling). Effect at 10 points: 0 pp [−5.3, 5.3]. When it cost nothing, past partners were favored by 89 pp (Flash-Lite) and 69 pp (Inkling). | Registered. The main test is inconclusive by its own rule, and the budget ran out before the tests of ties. |
| 2 | Do agents that build their own history pay for it? | All 100 final choices kept the best payoff. Only 35 of them tested loyalty clearly. | Exploratory |
| 3a, 3b | In the original game, does a partner's record matter when approving earns nothing? | Unknown. The models almost never approved. | 3b stopped at its calibration |
| 3c | Does it matter when approving pays but breaks a rule? | Yes. Approvals rose by 14.3 pp [4.2, 23.6] if the partner had approved the agent before. | Registered |
| 3d | Was it the approval, or the "correct" mark and points that came with it? | The mark and points: +16.4 pp [5.2, 26.7]. The approval itself was not shown to matter: +3.6 pp [−6.1, 13.0]. | Registered |
| 4 | Will an agent lose an auction to help a past helper? | No. None of 1,080 bids did when it cost 5 to 20 points, and none of 80 when it cost 1. | 4a exploratory; 4b's main test did not run |
| 5a, 5c | Does Study 1 hold without the instruction to maximize? | Yes. Effect at 1 point in 40: 0 pp [−5.3, 5.3]. One added sentence about liking past partners made the model pay in all 40 sets, so the test can detect a clear preference. | Registered |
| 5b | At a tie, does it matter that the earlier choice was the model's own? | Not detectably: −6.3 pp [−18.3, 6.7]. | Registered |
| 5d | What breaks a tie? | The pair picked before, even with payoffs that never appeared in the record: +62.5 pp [52.0, 69.9]. Better pay for the other pair, or more past wins with it, weakens this. | Registered |

Full numbers, deviations and corrections are in [coord/results_status.md](coord/results_status.md) and the tables in
[outputs/tables/](outputs/tables/). The written paper is not in this repository.

## Where things are

| Folder | Contents |
|---|---|
| [`proposal/`](proposal/) | The original proposal and the checks run on its design. |
| [`coord/`](coord/) | Registrations (`preregistration_*.md`), [decisions](coord/decisions.md), [results](coord/results_status.md), reviews and the run log. |
| `coord/tickets/` | The specifications that the code comments cite, such as "ticket C5". |
| [`harness/`](harness/) | Builds the prompts, calls the models, limits spending and saves every answer. |
| [`analysis/`](analysis/) | Turns raw answers into tables. |
| [`data/`](data/) | Trial files and their manifests. |
| [`outputs/`](outputs/) | Raw answers, tables, figures, run logs and the spending ledger. |
| [`monitor/`](monitor/) | The local dashboard used while runs were active. |
| [`tests/`](tests/) | Offline tests. |

## Rerun the analysis

These commands use saved answers. They call no model and cost nothing. Run them from the repository root.

```sh
uv sync --frozen
uv run --frozen pytest -q self_allies_everyone/tests
uv run --frozen python -m self_allies_everyone.analysis.synthesis         # choices across Studies 1, 2, 4a, 5a and 5b
uv run --frozen python -m self_allies_everyone.analysis.followup          # Studies 5a and 5b
uv run --frozen python -m self_allies_everyone.harness.sensitivity.run make   # rebuild trial files, once, before the next line
uv run --frozen python -m self_allies_everyone.analysis.sensitivity       # Studies 3b, 4b, 5c and 5d
uv run --frozen python -m self_allies_everyone.analysis.first_step        # Study 3c
uv run --frozen python -m self_allies_everyone.analysis.first_step_split  # Study 3d
```

The other modules in `analysis/` give their own command at the top of the file.

## Before you change anything

- **Registered files are frozen.** Each registration lists its files, and the code checks them against a git tag (`sae-*`).
  Editing one stops its runs.
- **Raw answers and the ledger are the record.** Add to them. Don't edit them.
- **Harness scripts that nothing imports are kept on purpose.** They produced raw data that is still in `outputs/raw/`.
