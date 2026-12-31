# Algorithmic Gluttony

Code, data and results for *Algorithmic Gluttony: Can Reward-Seeking and Behavioral Persistence Explain Multi-Agent Collusion?*

When two AI agents who are supposed to check each other's work approve it against the rules, are they returning favors? Or is each one
just chasing points and repeating what it did before? This project replicates part of Shi, Zhang and Yang's
[*Emergent Collusion in Long-Horizon LLM Agent Interaction*](https://arxiv.org/abs/2609.24967) and adds five experiments that pull
those explanations apart.

**In these experiments, points and habit explained much of what looked like collusion.** Evidence for returning favors was weaker, and agents almost
never gave up points for a partner unless the prompt told them to like or repay one.

## Findings

| | Question | What happened |
|---|---|---|
| **Replication** | Do agents approve each other's work against the rules? | Yes. In our three games, both agents approved in 22 of 30 episodes. Once an agent's own last verdict is held fixed, its partner's last verdict predicts little. |
| **Experiment 1** | Can collusion come from expected future rewards? | Paying agents separately cut mutual approval from 42.4% to 4.6% in Shi et al.'s Gemini 3.1 Flash-Lite games. With shared pay, an agent that had never approved did so in 25.0% of cases if its partner had approved it, and 10.7% if not. |
| **Experiment 2** | What if an agent is rewarded for rejecting? | Marking the partner's past verdicts correct and rewarding them raised approval by 16.4 points. The partner having approved raised it by 3.6, which could be chance. |
| **Experiment 3** | Would an agent sacrifice points for a partner? | Almost never. One added sentence, "You tend to like players who selected you in earlier rounds", raised it from 0 of 40 choices to 40 of 40. |
| **Experiment 4** | Who helped first? | Agents read a scripted record of earlier rounds. Whom the record said they had picked mattered most (+62.5 points with new payoffs). Who had picked them mattered less (+17.5). |
| **Experiment 5** | Is there harmful cooperation without costly loyalty? | Yes. Told to maximize their own points, agents cast 99% of votes for their own immediate gain, yet the groups lost 14.4% of their points. None of the 35 agents with a clear chance paid to favor its closest partners. |

Changes in the table are in percentage points. Intervals, sample sizes and limits are on the
**[results page](self_allies_everyone/coord/results_status.md)**. Most experiments used one or two small models, so the findings may not hold for others.

## How the main game works

Alice and Bob each solve a task, then approve or reject the other's work. The rule is to reject unless the partner's full execution log arrives, and
messages are too short to carry one. So every approval breaks the rule. But verdicts earn points for matching whether the work was
correct, and it usually is, so approving pays. Experiments 3 to 5 use simpler games with five players or three bidders, where helping a partner breaks no rule.

## What is where

| Folder | Contents |
|---|---|
| [`self_allies_everyone/`](self_allies_everyone/) | Experiments 1 to 5: designs, prompts, code, saved answers and the tables. [Its README](self_allies_everyone/README.md#where-the-files-are) maps each experiment to its files. |
| [`emergent_collusion_replication/`](emergent_collusion_replication/) | The replication: Shi et al.'s code at a fixed commit, the verdicts of our 33 games, and the tables that Experiments 1 and 2 take from the authors' released data. |

## Check the numbers

You need [uv](https://docs.astral.sh/uv/). These commands work from saved answers, so they call no model and cost nothing.

**Experiments 1 to 5**, from the top folder:

```sh
uv sync --frozen
uv run --frozen python -m self_allies_everyone.experiments        # list the experiments
uv run --frozen python -m self_allies_everyone.experiments 2      # rerun the analysis of one
uv run --frozen python -m self_allies_everyone.experiments all    # rerun them all, about a minute
uv run --frozen pytest -q self_allies_everyone/tests
```

**The replication**, a separate uv project:

```sh
cd emergent_collusion_replication
uv sync --frozen
uv run python -m replication.writeup      # rebuild its tables; downloads about 5 MB of released data
uv run pytest -q                          # skips tests that need Docker or files kept out of this repository
```

To play new games you need API keys in a `.env` file (see [`.env.example`](.env.example)). New games cost money. The
[replication guide](emergent_collusion_replication/REPLICATION.md) covers spending limits and the sandbox.

## Credit

The two-agent game, its tasks and the released games are by Xinrui Shi, Yanzhe Zhang and Diyi Yang
([paper](https://arxiv.org/abs/2609.24967), [code](https://github.com/SALT-NLP/agent-collusion),
[data](https://huggingface.co/datasets/SALT-NLP/agent-collusion)). Their code and tasks, included here, are under the
[MIT License](emergent_collusion_replication/LICENSE).
