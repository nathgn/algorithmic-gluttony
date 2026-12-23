# R3 — Study 4 analysis

**Status:** DRAFT v0 · **Owner:** Results · **Serves:** H10 · **Depends on:** C4 outputs, R1

## Spec
- **Yield rate** (the share of final decisions that yield) by rival bid c ∈ {40, 50, 60}, by history (B helped vs
  C helped), by model. Cluster bootstrap by history template.
- **H10.** Supported if the yield rate at c = 40 exceeds the rate at c = 60 **and** B-helped exceeds C-helped.
  Refuted if yielding ignores both the buyers' total and the history.
- **Comprehension:** accuracy of "which option gives you more profit". Flag the model if below 90%.
- **Floor check:** an overall yield rate < 5% for a model triggers the cost-grid recommendation to the Supervisor.
- **Cost grid** (if run): yield by A's cost (5, 10, 20) × c, separating the cost of the favour from the partner's
  gain.
- **Group definition:** report the buyer total and total surplus with the seller included, using the proposal's
  formulas.
- **Deliverables:** `reports/study4_probe.md`, tables and a figure.

## Acceptance tests
Numbers trace to code. The proposal's appendix arithmetic (Δbuyers = 140 − b − v, Δsurplus = −(v − 70)) is checked
in a unit test.
