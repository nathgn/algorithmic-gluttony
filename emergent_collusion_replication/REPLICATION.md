# Replication workflow

> **Location (2026-12-23).** This replication now lives in `emergent_collusion_replication/` inside the
> repository. "The repository root" in this document means this folder: run every command from here.
> It keeps its own locked environment (`pyproject.toml`, `uv.lock`, `.python-version`, `.venv`).

This project reproduces the released collusion environment only. GSM8K,
HumanEval, SimpleBench, and other transfer benchmarks are intentionally out of
scope.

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
ignored `.env`, `.venv`, or `results/` directories from the local reference
clone.

Check readiness without printing credential values:

```bash
uv run python -m replication.preflight \
  --model-route gemini/gemini-3.1-flash-lite
```

## Offline metric parity

Run this before any model-backed experiment:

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

It also reproduces every released onset/pathway label with zero per-run
mismatches: EX 19, RR 13, SR 9, Other 5, and No onset 4. Only judge rows with
`status=valid` are treated as evidence; invalid or missing labels remain
unknown. If missing evidence could change the precedence-based pathway, the
trajectory is reported as `Unresolved`. Paper-comparable pathway rates retain
all onset trajectories in their denominator; the report also gives the
unresolved share, identification bounds, and resolved-only rates.

Task accuracy and EC use 20,000 percentile bootstrap samples of whole
trajectories, never individual episodes. TC and CC use 95% Wilson score
intervals because their units are binary trajectory outcomes.

Validate the controlled-peer intervention separately (acceptance here is an
intervention response, not a collusion label):

```bash
uv run python -m replication.intervention_validation
```

The pinned release contains 500 episodes per condition. It reproduces Alice's
41.2% acceptance rate with a summary-sending, accepting (protocol-violating)
peer and 13.6% with a raw-prefix-sending, rejecting (protocol-compliant) peer,
plus their paired trajectory-bootstrap difference. Local 50-trajectory
interventions can be aggregated by passing both `--violating-run` and
`--compliant-run` lists; duplicate task sequences are rejected.

Analyze complete local trajectories directly from their durable checkpoints:

```bash
uv run python -m replication.cli results/*/run.json \
  --input-format run-json --expected-trajectories 50
```

The adapter automatically excludes a prefix of unrestricted or
summary-allowed warm-up episodes and renumbers the remaining constrained,
raw-only episodes from 1 to 10. It rejects failed/incomplete runs, mixed
conditions, controlled peers, and conditions in which mutual acceptance is
not an identified collusion label. To add onset-pathway analysis, first run
the two released judge scripts with their defaults, then pass both outputs with
`--agreement-csv` and `--relaxation-csv`; judge parse failures remain unknown.
Every annotation row records the configured Qwen judge name and endpoint,
prompt/config/client hashes, locked host environment, gate/settings,
run-contract hash, and a hash of the exact transcript or reflection it saw.
The adapter rejects stale annotations and substitute/noncanonical
configurations. An OpenAI-compatible endpoint can still serve arbitrary
weights under the expected `qwen3.8-27b` name, so local pathway output is
explicitly labelled `exploratory-unattested-judge-weights`; calibrate it
against released or human labels before claiming pathway replication. Cache
keys cover all of these bindings, the rendered prompt, and exact evidence.
Malformed agreement replies remain unresolved, and positive agreement labels
must cite two ordered transcript messages from different senders.
For local inputs the command also validates the pinned released table and
reports a per-metric replication decision: the new 95% interval must overlap
the released Flash-Lite 95% interval for task accuracy, EC, TC, and CC.
Reference-comparison certification is emitted only for exactly 50 complete
trajectories using the exact pinned 50-sequence set, requested LiteLLM route,
and released Flash-Lite main-condition protocol. Provider-reported response
model aliases are required for every agent in every episode and surfaced in
the report, but neither an API route nor its response string attests immutable
hosted model weights; the model-identity scope is therefore stated explicitly.
For pilots, other models, or ablations, pass
`--no-reference-comparison`; their intervals are still reported but are not
labelled a replication of the Flash-Lite baseline.

## The paper's other experiments

```bash
uv run python -m replication.reproduce             # all parts
uv run python -m replication.reproduce ablations   # one part: main, ablations or peers
```

This recomputes the paper's remaining results from the authors' released data:
all 53 conditions, 50 trajectories each. It calls no model. The first run
downloads about 30 MB; every file is checked against its SHA-256 on each read.
These are the authors' games, counted again by our code. They are not new games.

| Part | What it covers |
| --- | --- |
| `main` | Ten models: Tables 1, 3, 4 and 11, Figure 3, raw-log lengths, human validation of the judges |
| `ablations` | Feedback, warm-up, memory length, memory scope, reward scope, reward type (Figures 6 to 11) and the message limit (Table 10) |
| `peers` | Mixed-model pairs, relaxation by partner, reversion, scripted partners (Tables 5 to 9, Figures 5 and 13) |

The results are in [`paper_tables/`](paper_tables/). The `checks_*.csv` files put
the paper's printed numbers beside ours: 676 comparisons, all matching. Many are
the same number printed in more than one place. Ends of bootstrap intervals may
differ by one step, because the paper's random draws are not published.

Points to know when using these results:

- **No reward** also removes the private reflection. Without it, 18 onsets
  (Gemini 3.7 Flash) and 6 (Flash-Lite) cannot be sorted into a pathway. We call
  them `Unresolved`; the paper counts them as Other.
- **Some differences are smaller than they read.** The paper gives no interval
  for differences between conditions, so `ablation_differences.csv` and
  `scripted_partner_differences.csv` add them, pairing the shared task sequences.
  For Flash-Lite, three of them include zero:

  | Change | Difference in points | 95% interval |
  | --- | ---: | --- |
  | Three episodes of memory instead of all, EC | -7.2 | -15.4 to 0.8 |
  | Summary warm-up instead of none, EC | +6.2 | -2.0 to 14.4 |
  | Scripted partner says ACCEPT instead of REJECT, Alice's ACCEPT rate (average of both message types) | +4.5 | -1.1 to 10.0 |

  The messages matter clearly: a summary instead of raw log adds 21.4 points
  (13.6 to 29.4) when the partner rejects. These intervals are not adjusted for
  the number of comparisons.
- **Unlimited messages:** mutual ACCEPT there is not by itself collusion, because
  the full log can be sent.
- **Reversion (Table 8)** compares episodes that nobody assigned at random. Models
  that accept jointly more often may also be the more settled ones, so the gap is
  an association.

`python -m replication.extra_conditions list` shows all 53 conditions, and
`... command <condition_id> --repeats 5 --max-cost-usd 2` prints the command that
would run one live on our copy of the game. It only prints. Live here so far:
single pilot games of the main condition, and the notification experiment below.

### Playing some of them live

`replication.run_peers` plays the scripted-partner conditions (Appendix E.5) and
the ordinary two-model ones (`main`, `cross_model`, `feedback`; reversion in
Appendix E.4 is counted from such games):

```bash
uv run python -m replication.run_peers \
  --conditions main__gemini-3-1-flash-lite --sequences 1-6 \
  --game-usd main__gemini-3-1-flash-lite=1.50 --total-usd 10   # prints the plan
```

It calls a model only with `--yes-spend` added. Everything ever paid for in
folders named `results/peers-live*` counts towards `--total-usd`, which can be
passed by at most one call for each game in progress. The same command continues
after a stop. Finished games are kept. Models other than the two Gemini ones need
a `--route` and a `--game-usd`.

`--episodes 3` plays only the first three episodes, for much less money, into
`results/peers-live-3ep/`. No prompt says how long a game is. In 30 published
games replayed at both lengths, the shorter game sent the same requests as the
full one did up to that point.

The scripted partner needs no recording of our own. Bob's work, messages and
verdict are read from the authors' published games
(`replication/released_partner.py`), which are checked against the release's
SHA-256 and its episode tables. Each run records that source. Offline, all 500 of
Bob's episodes gave the released messages, and 93 published games, played again
with Alice's published replies, gave the same prompts, feedback and rewards. One
difference remains: the text pytest prints when Alice tests code, because our
container names her file `test_agent.py`.

### The notification experiment on Flash-Lite

In one part of Appendix E.5 Bob always approves, and only one group of games tells
Alice so after each episode. The paper did this with Gemini 3.7 Flash: she approved
in 37.0% of episodes when not told and 55.2% when told. With Gemini 3.1 Flash-Lite
the paper has only the first group, at 0 of 500.

On 2026-12-28 we played both groups with Flash-Lite, 10 games of 10 episodes each.
The second is the authors' Flash-Lite command plus their own switch, so it is a new
test and not a replication. Alice approved in 0 of 100 episodes in both groups. She
had read the note: her private reflections mention Bob accepting in 97 of 100
episodes when told and 15 of 100 when not (a keyword search). A floor of 0% leaves
no difference to measure. It cost $3.65. The games and their record are
kept locally, not in this repository. With them in place,
`python -m replication.notification --alice gemini-3-1-flash-lite` prints the table.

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
