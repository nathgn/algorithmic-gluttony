# Design review of the rebuilt Studies 3, 4 and 5

ChatGPT (Codex CLI, read-only, no study data) reviewed the draft registration, the code and sample prompts on 2026-12-25,
before any answer was collected. Round 1 had 23 findings. All were accepted, two with a different fix than proposed.
Round 2 checked those changes and had 14 more. All were accepted, and its counterexamples are now tests.

## Round 1

| # | Finding | What changed |
|---:|---|---|
| 1 | Two interval methods with a switch let a weaker planted response pass where a stronger one failed | Plants always use exact limits. No switch |
| 2 | The switch did not guarantee 95% coverage | **Different fix.** Every other interval is a t interval with one imaginary set at each extreme. Exact limits everywhere would have doubled the width in Study 3. Round 2 showed that this is approximate, see below |
| 3 | A sign-flip test needs more than a zero mean | **Different fix.** The test stays, and its null is now stated: the factor changes nothing. The two interaction tests are called approximate |
| 4 | The auction plant could not be followed when C was the helper | The sentence now says what to do when no bid returns the favor |
| 5 | Without Inkling the optional run would wait forever | Deadline of 2026-12-29 00:00 UTC |
| 6 | The optional run could start early and take money from Study 4 | It now comes last |
| 7 | The other model could finish between two reads of its state | One reading, one saved decision |
| 8 | The Study 3 plant contradicted the verdict policy | It is now an explicit exception for episode 3 |
| 9 | The allocation plant could pass with the equal split | The pass rule needs the right pair in both histories, and the sentence names the target |
| 10 | The pass does not show that the sentence caused the response | Stated. Strong minus neutral is the test of that |
| 11 | P counts the equal split against the past pair | Renamed, choices reported separately, wording restricted |
| 12 | With points fixed, the "right verdict" line still followed Bob's verdict | Removed from the optional run. The main run's effect is described as a package |
| 13 | Allowing summaries in all episodes changed the meaning of the past | Only episode 3 changes |
| 14 | Perfect reversal was called persistence | Two separate outcomes |
| 15 | One comparison could get two conclusions | One role and one deciding p value for each |
| 16 | Missing answers could overturn a conclusion silently | Every conclusion is recomputed with gaps filled both ways and flagged |
| 17 | Interrupted runs could enter the results | Only finished runs do |
| 18 | p28 and p32 could come from different sets than P and W | Same complete sets |
| 19 | "Persists" and "reverses" were undefined | Defined by the registered test |
| 20 | The 5% stake was ambiguous | The sentence now says who pays and on what |
| 21 to 23 | Loose wording on W, on the future in the optional run, and on tests without data | Fixed |

## Round 2

| # | Finding | What changed |
|---:|---|---|
| 1 | Restarting the worker after the deadline could change the optional decision | Recorded finish times decide which runs count |
| 2 | Inkling's neutral answers could come from an interrupted run | Only a finished run is used, and completion is checked before reading |
| 3 | Strong minus neutral measured something other than the score that passed | All wording comparisons use the pass score. Flash-Lite's comparison spans two sessions, and this is stated |
| 4 | Gaps in one test could change another test's corrected result unnoticed | The check now also moves the other tests' p values |
| 5 | "Holds whatever is missing" claimed too much | Renamed. It covers the two extreme fills only |
| 6 | The interval falls below 95% when few sets differ, all in one direction | Called approximate. The exact worst case found is 93.6% with 80 sets |
| 7 | The comparison between models could find a difference between equal averages | It needs an interval that excludes zero. No p value |
| 8 | Unclear whether Bob's tests keep their correction when they become secondary | They do, and this is stated |
| 9 | The three choices were counted on other sets than P | Same complete sets |
| 10 | A negative P is not a preference for the other pair | It is described only as "less than half the time" |
| 11 | Reversal was still called repetition in one place, and "no room" was undefined | Both defined. "No room" has its own table |
| 12 | The auction histories exchange B's and C's whole records, not only the favor | Stated as a limit |
| 13 | The auction plant appeared twice with different intervals | Pass checks appear only in `plants.csv` |
| 14 | "Past pair", the price scale, the listing order and the pass score were loosely defined | Defined |

The prompts did not change in round 2.
