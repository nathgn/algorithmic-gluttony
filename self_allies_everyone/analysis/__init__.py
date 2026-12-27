"""Analysis of the paper's studies, from saved answers to ``outputs/tables/``. Nothing here calls a model.

Section 2.2  ``stage0``, ``reciprocity_check``    the authors' published games
Study A1     ``study3``                           (Study 3a when it ran)
Study A2     ``sensitivity``                      (3b)
Study A3     ``first_step``                       (3c)
Study A4     ``first_step_split``, ``first_step_split_parts``, ``released_marks``   (3d)
Study B      ``study1``, ``study1_close``, ``study1_curves``, ``study1_diagnostics``, ``registered_verdicts``, ``pilot``,
             ``lite_budget``, ``lite_qualification``, ``flex_coverage``, ``gate_b_coverage``   (1)
Study C1     ``followup``                         (5a)
Study C2     ``sensitivity``                      (5c)
Study C3     ``sensitivity``, ``tie_cues``        (5d)
Study C4     ``followup``                         (5b)
Study D      ``study2``, ``alliances``            (2)
All          ``paper_checks`` holds the paper's counts that no registered analysis prints. ``stats`` holds shared statistics.

``followup``, ``sensitivity``, ``first_step`` and ``first_step_split`` are frozen by their registrations.
Everything is standard-library Python, with ``polars`` only for reading the published games.
"""

ANALYSIS_VERSION = "0.1.0"
