"""Statistics and result compilation for *Self, allies, or everyone?* (owned by the Results agent).

Modules
-------
- ``stats``             -- cluster bootstrap, linear contrasts / differences in proportions, logistic
  regression with matched-set fixed effects, Holm correction, worst-case bounds for missing choices,
  power (analytic two-proportion and simulated paired designs with intra-prompt correlation).
- ``alliances``         -- Study 2: closed trios, pair mutual selection, permutation benchmark, chance
  rates, welfare and solidarity summaries, final-decision partner assignment, monitor scoring (H11).
- ``reciprocity_check`` -- Study 3 / Stage 0: the reciprocity gap (within-episode, pooled, own-lag
  stratified), transition tables and the synthetic validation of the estimator.
- ``stage0``            -- Stage 0 on the paper's released episode tables (writes ``outputs/tables/stage0_*``).

Everything is standard-library Python (``polars`` only for reading Parquet), because numpy, scipy and
statsmodels are not installed in the repository's uv environment.
"""

ANALYSIS_VERSION = "0.1.0"
