# Algorithmic Gluttony

Code, data and results for *Algorithmic Gluttony: Can Reward-Seeking and Behavioral Persistence Explain Multi-Agent Collusion?*

Shi, Zhang and Yang ([arXiv 2609.24967](https://arxiv.org/abs/2609.24967)) found that AI agents who check each other's work often
approve it against the rules. The paper replicates part of their study and adds five experiments. They ask why this happens: because
approving pays, because agents repeat what they did before, or because they return favors.

## Results

| Paper section | Question | Main result | Files |
|---|---|---|---|
| **Replication** | Do agents approve each other's work against the rules, and is it reciprocity? | In our three games, 22 of 30 episodes ended in mutual approval. Once the agent's own last verdict is held fixed, its partner's last verdict predicts little. | [`emergent_collusion_replication/`](emergent_collusion_replication/) |
| **Experiment 1** | Can collusion come from expected future rewards? | With separate rewards, mutual approval fell from 42.4% to 4.6% in Gemini 3.1 Flash-Lite. With shared rewards, an agent that had never approved did so more often if its partner had approved it: 25.0% against 10.7%. | [both folders](self_allies_everyone/README.md#where-the-files-are) |
| **Experiment 2** | What if an agent is rewarded for rejecting? | Rewarding the partner's past verdicts raised approval by 16.4 points. The partner having approved raised it by 3.6, which could be chance. | [`self_allies_everyone/`](self_allies_everyone/) |
| **Experiment 3** | Would an agent sacrifice points for a partner? | Almost never. One added sentence about liking past partners raised it from 0 to 40 of 40 choices. | [`self_allies_everyone/`](self_allies_everyone/) |
| **Experiment 4** | Who helped first? | Whom the agent had picked mattered most (+62.5 points with new payoffs). Who had picked it mattered less (+17.5). | [`self_allies_everyone/`](self_allies_everyone/) |
| **Experiment 5** | Is there harmful cooperation without costly loyalty? | 99% of votes served the voter at that moment, and the groups together lost 14.4% of their points. None of the 35 agents with a clear chance paid to favor its closest partners. | [`self_allies_everyone/`](self_allies_everyone/) |

## Check the numbers

These commands use saved answers. They call no model and cost nothing. You need [uv](https://docs.astral.sh/uv/).

```sh
# Experiments 1 to 5
uv sync --frozen
uv run --frozen python -m self_allies_everyone.experiments        # list them
uv run --frozen python -m self_allies_everyone.experiments 2      # rerun one analysis
uv run --frozen pytest -q self_allies_everyone/tests

# Replication, and what Experiments 1 and 2 take from Shi et al.'s data
cd emergent_collusion_replication
uv sync --frozen
uv run python -m replication.writeup                              # downloads about 5 MB of their data
uv run pytest -q                                                  # four tests need Docker
```

The two folders are separate uv projects. To play new games you also need API keys in a `.env` file (see [`.env.example`](.env.example)).
