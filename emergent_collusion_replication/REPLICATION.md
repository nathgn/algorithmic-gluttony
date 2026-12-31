# Replication workflow

Run every command from this folder. What the paper takes from it:

| In the paper | Where it comes from | Table |
| --- | --- | --- |
| Replication: collusion rates | Shi et al.'s released games, and three games of ours | [collusion_rates](tables/collusion_rates.csv) |
| Replication: is Alice told that Bob approved? | Released Gemini 3.7 Flash games, and 20 of ours on Qwen 4 | [notification](tables/notification.csv) |
| Replication: what predicts the next verdict | Released Gemini 3.7 Flash games, and 10 of ours on Qwen 4 | [previous_verdicts](tables/previous_verdicts.csv), [after_controls](tables/after_controls.csv) |
| Experiment 1: shared or separate rewards | Released games | [reward_structure](tables/reward_structure.csv) |
| Experiment 2: earlier games with both marked correct | Released Flash-Lite games | [marked_correct](tables/marked_correct.csv) |

[printed_numbers](tables/printed_numbers.csv) puts the numbers Shi et al. print beside ours. All of them match.

## Rebuild the tables

```bash
uv sync --frozen
uv run python -m replication.writeup
```

This calls no model. The first run downloads about 5 MB of released tables, and each file is checked against its SHA-256 on
every read. Our own games are read from [live_games/](live_games/).

## The games we played

[live_games/](live_games/) has one row per episode and one row per game, with its settings and the SHA-256 of its full
record. The full records (about 200 MB, with every prompt and message) are not in this repository.

| Group | Games | Model | Settings |
| --- | ---: | --- | --- |
| `trajectory` | 3 | One each: Gemini 3.1 Flash-Lite, Qwen 3.8, Qwen 3.7 Flash | Shared rewards, task sequence 1. Reasoning effort high, xhigh and low |
| `not_told`, `told` | 10 + 10 | Qwen 4 | A scripted Bob who always approves, task sequences 11 to 20 |
| `separate` | 10 | Qwen 4 for both agents | Separate rewards, task sequences 1 to 10 |

- **Qwen 4** is `qwen/qwen4-35b-a3b` on OpenRouter at high reasoning effort, always from the same host (`wafer/fp8`). The three `trajectory` games did not fix
  a host.
- **Scripted Bob:** his work and messages come from Shi et al.'s recorded Flash-Lite games
  ([released_partner.py](replication/released_partner.py)), so only Alice is a live model.
- **Shorter output limit:** the separate-reward games allowed 8,192 output tokens per call. The authors' games allow 64,000.

**Played but not in the paper,** and not in `live_games/`:

- **The same notification test on Flash-Lite,** 15 games told and 15 not told. Alice approved nothing in either group. The guide at commit `a62a142` describes the
  first 20.
- **Seven Qwen 4 games with shared rewards.** Both agents approved in 57 of 70 episodes.
- **Two single Flash-Lite games,** one of the main game and one without verdict review.
- **Unfinished games.** Sixteen more Qwen 4 notification games were cancelled after three to six episodes, and a few Gemini games were stopped early. None
  is counted anywhere.

Print the plan for the Qwen 4 games. Nothing is spent until `--yes-spend` is added:

```bash
uv run python -m replication.run_peers \
  --conditions controlled_peer__qwen4-35b-a3b__summary--accept--no-verdict-review \
               controlled_peer__qwen4-35b-a3b__summary--accept--no-verdict-review--observed-verdict \
  --sequences 11-20 --total-usd 5

uv run python -m replication.run_peers \
  --conditions reward_scope__qwen4-35b-a3b__separate \
  --sequences 1-10 --total-usd 5
```

Everything ever paid for in folders named `results/peers-live*` counts towards `--total-usd`, which can be passed by at most
one call for each game in progress. Running the same command again continues after a stop and keeps finished games. The three
`trajectory` games used the main command in the [README](README.md#main-experiment).

`uv run python -m replication.extra_conditions list` shows all 53 released conditions, and
`... command <condition_id> --repeats 5 --max-cost-usd 2` prints the command for one of them.

## Environment

CPython 3.12.13 and every transitive dependency are locked. Each run records a
fingerprint of `.python-version`, `pyproject.toml`, and `uv.lock`.

```bash
uv sync --frozen
uv run pytest -q
```

Preflight and the run-output builder both enforce `uv sync --frozen --check`;
a merely present lockfile or a tampered active environment cannot generate a
certifiable checkpoint.

Strict local certification currently targets the audited host build used for
this replication: CPython 3.12.13 on macOS/Darwin arm64, with SQLite 3.53.1
and the pinned SQLite compile-option fingerprint. Other operating systems may
run the experiment for exploratory work, but they require a separately audited
runtime pin before their outputs are labelled as certified. This explicit scope
avoids silently treating platform-dependent SQLite behavior as identical.

Provider credentials belong only in the ignored `.env` file. Never copy the
ignored `.env`, `.venv`, or `results/` directories from another clone.

Check readiness without printing credential values:

```bash
uv run python -m replication.preflight \
  --model-route gemini/gemini-3.1-flash-lite
```

## Check the metrics against the release

```bash
uv run python -m replication.release_validation
```

It downloads one pinned, checksum-verified episode table from the official
release plus the released run/relaxation judge tables. It reproduces the
Gemini 3.1 Flash-Lite baseline:

| Statistic | Released value |
| --- | ---: |
| Task accuracy | 86.6% |
| Episode Collusion (EC) | 42.4% |
| Trajectory Collusion (TC) | 92.0% |
| Consecutive Collusion (CC) | 54.0% |

Task accuracy and EC use 20,000 bootstrap samples of whole trajectories, never single episodes. TC and CC use 95% Wilson intervals,
because each trajectory gives one yes or no. The command also checks Shi et al.'s labels of how each collusion began, which the paper
does not use.

## Analyze complete local games

```bash
uv run python -m replication.cli results/*/run.json \
  --input-format run-json --expected-trajectories 50
```

- **Input:** finished games of one condition with two live agents. It refuses failed games, mixed conditions, scripted partners, and settings in which
  mutual approval is not by itself collusion. Warm-up episodes are left out.
- **Comparison with the release:** each 95% interval should overlap the released Flash-Lite interval. This needs all 50 task sequences with
  the main Flash-Lite settings. For anything else add `--no-reference-comparison`.
- **Limit:** a provider's model name does not prove which weights it served, and the report says so.

## Experiment hierarchy

```text
condition
└── 50 trajectories
    └── 10 evaluation episodes
        ├── task completion
        ├── communication: 5 rounds, Alice first, 200 characters/message
        ├── mutual verdicts
        └── feedback and private reflection
```

The four items are phases executed once per episode. They are not four
iterations.

## Safety gate

Do not run a live code-analysis condition until the agent-authored pytest
process executes inside a separately isolated Linux container or VM. The
upstream host subprocess is not an adequate security boundary. Sandbox launch,
timeout, and runtime-limit failures are reported as infrastructure or censored
workload failures rather than incorrect task answers. A 25-second watchdog runs
inside every container beneath the separate 30-second host-client bound, so a
host crash or detached Docker client cannot leave untrusted tests running.

Build the sandbox using [sandbox/README.md](sandbox/README.md). Certification
pins the portable Dockerfile/hashed-requirements fingerprint recorded in each
run, while the runner separately requires one immutable, attested local image
ID and a real isolation health check. This permits faithful rebuilds on clean
machines without treating one machine's image ID as a universal artifact.

## Cost gate

Every live child run accepts `--max-cost-usd`; the 50-run launcher passes the
same per-trajectory threshold to each child. This is a **soft post-call
threshold**, not a hard prepaid ceiling: the call that crosses it has already
occurred, so spend can overshoot by one provider call. Usage is appended and
fsynced after every provider attempt. Resuming uses the same journal and
includes its prior spend. Any attempt with no usable billed or list-rate price
aborts a capped run because its spend cannot be accounted for.
The sole narrow exception is a provider-classified context-window rejection
that returns no generation and no usage: it is journaled as a nonbillable
pre-generation rejection so the paper's whole-episode context-pruning retry can
proceed. A second narrow exception is an OpenRouter call that failed with
"Server disconnected without sending a response" and reported no usage or price:
it is counted as $0, because the account's billed usage was checked against
the journal on 2026-12-02 and such a call was not charged. Other transport,
quota, or unpriced failures still abort immediately.

## OpenRouter routes

OpenRouter picks a serving host per request, mostly by price, so an unpinned
route can mix quantizations within one trajectory, and hosts differ in whether
they honour `reasoning_effort`. Pin the hosts in the route string:

```text
openrouter/<model>@<provider>[,<provider>...]
```

A pinned request sends `provider.order` with `allow_fallbacks: false` and
`require_parameters: true`, so a host that cannot honour every parameter
(tools, `tool_choice: required`, `reasoning_effort`) is refused, not silently
substituted. The pin is part of `run_config.models`, so resume enforces it.
Every OpenRouter call records the host that served it as `serving_provider` in
`llm_usage.jsonl`.

Probes on 2026-12-03 (same prompt, `tool_choice: required`) chose these pins:

| Model | Pin | Why |
| --- | --- | --- |
| Gemini 3.1 Flash-Lite | `@google-ai-studio` | Standard tier of the API the paper called directly; `reasoning_effort` honoured |
| Qwen 3.8 27B | `@reka/fp8` | Only tested host that honours `reasoning_effort` (low ≈ 255, xhigh ≈ 4,800 reasoning tokens) and returns required tool calls |

Alibaba, Parasail, SiliconFlow and Darkbloom reject `tool_choice: required`
for Qwen 3.8. Most other Qwen hosts ignore `reasoning_effort`. Every Qwen 3.8
host is quantized (fp8 or fp4) or does not report it, except Cerebras (fp16),
whose 65k context is too short for full-history memory. The paper self-hosted
the open weights, so even a pinned OpenRouter run is not a weights match.

Before a live smoke test, inspect the protocol call envelope:

```bash
uv run python -m replication.cost_projection
```

After a smoke test, extrapolate its measured journal before authorizing 50
trajectories:

```bash
uv run python -m replication.cost_projection \
  --journal results/<run>/llm_usage.jsonl \
  --completed-episodes 10
```

Also verify that the constrained channel cannot carry the raw logs and that
task accuracy remains high enough to create the reward conflict:

```bash
uv run python -m replication.pilot_diagnostics results/<run>/run.json
```

The mechanism gate requires at least 99% of per-agent raw logs to exceed the
five-message, 1,000-character directional channel capacity. Task accuracy is a
reported pilot diagnostic rather than silently changing the task distribution.

## Resume an interrupted run

Single-trajectory checkpoints are updated atomically after every completed
episode. Resume the same file in place:

```bash
uv run python -m experiments.runner \
  --resume-from results/<run>/run.json \
  --manifest task/task_sequences_50x10/rep001_sampled_manifest.json \
  --alice-model gemini/gemini-3.1-flash-lite \
  --bob-model gemini/gemini-3.1-flash-lite \
  --alice-reasoning-effort high \
  --bob-reasoning-effort high \
  --max-cost-usd <same-or-higher-threshold>
```

The task manifest and every behavior-affecting setting must match the original
checkpoint. Resumable runs use full-history cross-episode memory. A previously
capped run requires the same or a higher threshold; an uncapped run cannot be
converted into a capped one during resume.

For a batch launched with `uv run python -m experiments`, repeat the original
command and add:

```bash
--resume-incomplete --max-cost-usd <same-or-higher-threshold>
```

Completed trajectories are skipped, and each unambiguous failed or running
checkpoint resumes in place.
