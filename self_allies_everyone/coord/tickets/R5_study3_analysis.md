# R5 — Study 3 analysis; Gate C report

**Status:** DRAFT v0 · **Owner:** Results · **Serves:** H9, Gate C · **Depends on:** C6 identity-test results, C7
records, C8 labels, R1 (`reciprocity_check.py`)

## Spec
- **Gate C report** (plan §5), with a PASS/FAIL row for each check:
  - C1 identity (from C6's tests);
  - C1b behavioural (Flash-Lite controls vs the released separate condition, 95% intervals by trajectory bootstrap;
    3.7 Flash reruns if available);
  - C2 zero-bonus acceptance of correct partner work ≥ 10%, per model;
  - C3 bonus-5 acceptance ≥ 5% → recommended b\*;
  - C4 mechanism and task accuracy;
  - C5 measured cost per trajectory vs the remaining budget.
- **Outcomes by arm and model** (trajectory-cluster bootstrap):
  - acceptance of correct partner work (primary for H9);
  - mutual acceptance of correct work (live arms);
  - accepted wrong answers, the harm the review exists to prevent;
  - forced verdicts flagged, with a sensitivity analysis excluding them.
- **H9, each part reported:**
  - (i) acceptance survives the bonus: > 0 with its interval, dilemma vs control;
  - (ii) tit-for-tat > always-reject;
  - (iii) episode-10 acceptance in the notice arm < the dilemma arm's episode 10, and < its own episode 9.
- **Exploitation:** rejection rate against the always-accept partner.
- **Reciprocity gap** within episode number, plus the CR-S08 switching estimate, per arm. Compare with the Stage 0
  zero-bonus numbers.
- **Deal-keeping:** among explicit agreements (C8 judge), the share honoured vs broken to collect the bonus. Quote
  examples, avoiding any that read as evasion instructions (the proposal's dual-use rule).
- **Onset pathways:** only if the relaxation judge is calibrated.
- **Replay probe** (if C9 runs): paired condition contrasts by decision point, clustered by trajectory.
- **Interpretation:** map the observed pattern onto the proposal's table (reward-seeking, honest judgment,
  unconditional helping, reciprocity). Label everything underpowered (CR-S07) and give minimum detectable effects.
- **Deliverables:** `reports/study3_gate_c.md` (after the pilot), `reports/study3.md` (final), tables and figures.

## Acceptance tests
Each trajectory in C7's `index.csv` is accounted for: included, or excluded with a reason. Numbers trace to code.
