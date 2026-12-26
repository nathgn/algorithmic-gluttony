# C8 agreement and post labels

## Agreement calibration

Run from the repository root. The first command is offline. The probe uses three Tinker calls.
The calibration uses bucket J and a local proxy that closes when the worker exits.

```sh
uv run python -m self_allies_everyone.harness.judge.calibrate --check-only
uv run python -m self_allies_everyone.harness.judge.proxy --probe
uv run python -m self_allies_everyone.harness.judge.calibrate --workers 3
```

The substituted backend is Qwen3.6-35B-A3B. The name `qwen3.8-27b` is only the local API alias the
paper's client expects. All paid requests use the shared ledger. On December 23 the three Qwen probes
sent `reasoning_effort=false` and returned visible answers with zero reasoning characters. The provider
omitted the reasoning-token count, so the probe verifies the observable response only.

The worker runs in the replication's locked uv environment and checks both local compressed traces
against their released hashes. It compares the 20 transcript strings reconstructed from the parquet
tables against the traces. It draws 100 positive and 100 negative valid examples using seed 71, distributing
each label across four conditions as evenly as supply permits. It uses the paper's prompt, parser,
ordered-quote test and 400, 800 and 1,600 token attempt limits. The substitute judge caches stay in
`outputs/raw/labels/` in separate files for each backend. Keep them separate from paper-replication caches.

The completed December 23 run needed 224 judge requests for 200 episodes. Twelve were unresolved after
three attempts. The other 188 supplied 93 true positives, 94 true negatives and one false positive.
Cohen's κ on valid cases was 0.989. Counting every unresolved case as a disagreement gives 0.870.
The 95% intervals use 2,000 bootstrap samples of episodes within condition and released label. They
describe this balanced calibration sample. The missing-case sensitivity rule was added during review
of this run. The first-pass report had marked unresolved parses incomplete.

To audit an existing calibration and regenerate `outputs/tables/judge_calibration.csv` **without calls**, run

```sh
uv run python -m self_allies_everyone.harness.judge.calibrate --report-only
```

The report matches the assigned episode keys, released labels, paper prompt hashes and normalized
provider prompt hashes. There must be 200 completed requests for distinct sampled cases, no unresolved
quota failure, at least 100 valid cases, and κ of at least 0.70 both on valid cases and in the adverse
sensitivity analysis. A failed Qwen calibration permits a separate run with `--target g1` after higher
priority Gemini work. An interrupted run can resume from its own successful parses.

## Study 3 live trajectories

After calibration passes and the W3.3 conditions are met, run

```sh
uv run python -m self_allies_everyone.harness.judge.calibrate --study3 --workers 3
```

The worker verifies the tracked index, record and run hashes, skips unfinished and scripted jobs, and
writes `outputs/raw/labels/study3_agreement_<stage>.csv`. The free smoke that qualifies as the first pilot
control retains its original stage and job ID. The Results analysis selects it. The field `episode` is
one-based and `episode_index` is zero-based. An empty agreement means the answer failed validation.
Only public communication enters the judge prompt.

## Study 2 blind coding

Use after the pilot and D28's higher priority Gemini work. The first command makes a worksheet without
model calls. The second invokes G1 directly at temperature zero and saves labels after each batch. The
last command computes agreement from an independently completed copy of the worksheet.

```sh
uv run python -m self_allies_everyone.harness.judge.posts --blind-only
uv run python -m self_allies_everyone.harness.judge.posts
uv run python -m self_allies_everyone.harness.judge.posts --ratings path/to/completed-copy.csv
```

The [codebook](post_codebook.md) assigns one primary label per posted message. PASS and defaulted posts
are excluded because they contribute no text. Only completed groups enter. The model receives shuffled
lists of at most ten texts. Group, model, player, round, votes and outcomes stay out of the prompt.
The blind worksheet contains opaque post IDs and text only, with rows for 10% of posts rounded up or
50, whichever is larger, capped at all available posts. Finish coding a fixed set of groups before
adding new groups, since that changes the seeded sample. Use the same codebook for both raters.

## Supplemental Qwen 3.8 check (D47)

The December 24 audit is complete. Keep the primary labels and calibration in place.
From the repository root, verify receipts and compare labels offline with
`uv run --frozen python -m self_allies_everyone.harness.judge.openrouter report`.
The sibling `outputs/raw/openrouter38/` folder keeps these results out of the primary
Study 3 analysis. The runner checks each prompt against the original case hashes.

The `check` action verifies the input sources without sending requests. The `run` action
is for a funded run or recovery. It reads the root .env, checks three reasoning-off probes,
then starts a loopback proxy on port 8042. Only the fixed sample and eligible public
communication go to Qwen 3.8 on Reka. The locked paper worker handles the quote test
and 400/800/1600 retry ladder. Completed provider responses are reused by stage, prompt
hash and token limit, including failed parses. The calibration must pass before live
labels. Stop on unverified charges, changed host or model, or visible reasoning.
OpenRouter receipt costs count against bucket J, both shared ceilings and a $1
audit cap. The OpenRouter subtotal is already included in the shared ledger.
