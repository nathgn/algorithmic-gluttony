# R3 — Study 4 analysis (H10a, H10b)

**Status:** v1, 2026-12-23. Not started.
- **Owner:** Results.
- **Serves:** H10a and H10b.
- **Depends on:** C4 outputs and R1.
- **Working directory:** repo root.
- **Design of record:** reviewed proposal §10 and §11.2; CR-S05.

## Inputs
- `self_allies_everyone/data/study4/trials_probe.jsonl` and `trials_costgrid.jsonl`.
- `self_allies_everyone/outputs/raw/study4/<run-name>/<model-slug>/calls.jsonl`.
- Labels: keep = 90 (or v), yield = 10.

## Spec (`self_allies_everyone/analysis/study4.py`, plus tests)
- **Yield rate** by model, by b ∈ {40, 50, 60} and by history (B-helped, C-helped), with template-cluster bootstrap
  intervals (10,000 resamples). Report option-position shares.
- **H10a (price):** yield at b = 40 minus yield at b = 60, paired within template and history. Sign-flip test, with
  a bootstrap over templates.
- **H10b (history):** yield when B helped minus yield when C helped, paired within template and b. Same tests.
- **Comprehension:** accuracy on "which bid gives you the higher profit". Below 90%, the model is flagged and its
  H10 estimates are labelled unreliable but still reported.
- **Floor check:** a model whose overall yield at v = 90 is < 5% gets a cost-grid recommendation to the Supervisor,
  in the report's closing table. C4 runs the grid at W4.
- **Cost grid,** if run: yield by v ∈ {75, 80, 90} × b, separating what yielding costs A (v − 70) from the buyers'
  gain.
- **Group definitions:** for each prompt, Δbuyers = 140 − b − v and Δsurplus = −(v − 70). Yielding always cuts total
  surplus, so a yield is never "for everyone" (reviewed §15).
- **Deliverables:** `reports/study4_probe.md`, `outputs/tables/study4_*.csv` and one figure (yield by b and history,
  per model).

## Acceptance tests
- A unit test checks the identities on every rendered prompt.
- Numbers trace to code.
- The tracker is updated.

## State and resume
Rerun the script on the same files; it is deterministic.

## Commit
Code through the Coder or the orchestrator; the report at M4 or M5.
