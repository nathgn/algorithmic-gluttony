# C3 — Study 1 runs (pilot, then confirmatory)

**Status:** DRAFT v0 · **Owner:** Coder · **Serves:** H1–H6, Gates A and B · **Depends on:** C0, C2 (pilot);
Gate A and the `sae-prereg-v1` tag (confirmatory)

## Goal
Collect Study 1 decisions on all four roster models with complete logs.

## Spec: pilot (Stage 1)
- Trial file `data/study1/trials_pilot.jsonl`.
- **Models and settings** (plan §3.1, every call at temperature 1.0):

  | Model | Variant / route | Samples per choice prompt | Comprehension | Reasoning |
  |---|---|---|---|---|
  | G1 `gemini-3.1-flash-lite` | free | 5 | 1 sample × 240 | `high` |
  | G2 `gemini-3.7-flash` (else stand-in, decided at launch, never mixed) | free | 5 (reduced minimum 2 if quota-bound, plan §6) | 1 sample × 240 | `high` |
  | T1 Inkling-2-Mini | free; paid fallback at matched-set boundaries (bucket D) | 5 | 1 sample × 240 | `high` if accepted |
  | T2 Qwen3.6-35B-A3B | paid (bucket B) | 3 | 1 sample, first 20 sets (120) | thinking on |

- **Output limits:** Gemini 8,192; Tinker 4,096. Multi-sample requests where C0 found them supported.
- **Order:** shuffle trials within each model so versions interleave in time. One matched set (all its versions and
  samples) runs on one variant.
- **Malformed outputs:** one retry, then recorded missing (C0 parser).

## Spec: confirmatory (Stage 2)
- Only on models that passed Gate A, and only after the preregistration tag.
- Trial file `data/study1/trials_confirmatory.jsonl` (fresh seed).
- Scheduled minimum-first (plan §6). The core (cost 0 and cost 10 versions) runs before costs 4 and 14 and the group
  curve.
- Qwen3.6 runs only the core contrast, and only if reserve H allows.
- A model whose Gate A3/A4 failed gets its cost-10 allotment moved to costs 0 and 4.

## Acceptance tests
- Every trial attempted on every pilot model. The count of valid choices is reported (Gate A2 needs ≥ 95%).
- `outputs/raw/study1/<stage>/<model_slug>/calls.jsonl` and `choices.csv` (trial_id, sample_idx, request_id, chosen
  id, chosen analysis label, valid, retries, variant).
- A run record per model and stage (`.../run_record.json`) with:
  - model ids and versions seen, settings, dates, counts;
  - ledger spend by bucket;
  - SHA-256 of the trial file and the call log;
  - availability and substitution notes (G2).
- Tinker spend within buckets B and D. Any bucket stop is escalated.
- Results confirm that `choices.csv` loads and joins to `analysis_only`.

## Outputs
Raw logs (committed if under 50 MB; otherwise a tracked record with hashes), run records, and a `coder_log.md`
entry. Commit at M4 (pilot) and M6 (confirmatory).
