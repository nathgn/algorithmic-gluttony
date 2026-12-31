"""Analysis of the paper's experiments, from saved answers to ``outputs/tables/``. Nothing here calls a model.

Experiment 1a       ``paper_checks``                                  (Study 3a when it ran)
Experiment 1b       ``sensitivity``                                   (3b)
Experiment 1c       ``first_step``                                    (3c)
Experiment 2        ``first_step_split``, ``first_step_split_parts``  (3d)
Experiment 3a       ``paper_checks``                                  (1)
Experiment 3b       ``followup``, ``paper_checks``                    (5a)
Experiment 3c       ``sensitivity``                                   (5c)
Experiments 3d, 3e  ``paper_checks``, ``sensitivity``                 (4a, 4b)
Experiment 4        ``sensitivity``, ``tie_cues``, ``paper_checks``   (5d, with 1 and 5b)
Experiment 5        ``study2``, ``alliances``, ``paper_checks``       (2)

``paper_checks`` counts from the raw answers what no registered analysis prints. ``stats`` and ``study1`` hold shared statistics.
``followup``, ``sensitivity``, ``first_step`` and ``first_step_split`` are frozen by their registrations. The paper's replication
section is computed in ``emergent_collusion_replication/``.
"""

ANALYSIS_VERSION = "0.1.0"
