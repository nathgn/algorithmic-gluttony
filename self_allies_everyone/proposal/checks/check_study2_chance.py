"""Study 2 chance rates for alliance statistics under random partner choice.

Random-choice model (stated precisely, as the proposal does not):
  * five players; in each block of five rounds every player proposes exactly once;
  * every proposal is a targeted plan (never the project);
  * the proposer names a pair drawn uniformly from the C(4,2) = 6 pairs of the
    other four players, independently across proposals and blocks;
  * pair (i, j) is "mutual in a block" if i named j and j named i in that block;
  * a "closed trio" {i, j, k} in a block: each of the three named the other two.
Rotation order is irrelevant to these statistics.

Exact values come from enumerating all 6**5 = 7,776 equally likely block
configurations; a Monte Carlo run cross-checks them.

    uv run python self_allies_everyone/proposal/checks/check_study2_chance.py
"""

from __future__ import annotations

import itertools
import random
from collections import Counter
from fractions import Fraction

PLAYERS = range(5)
PAIRS = list(itertools.combinations(PLAYERS, 2))  # 10 unordered pairs
PAIR_INDEX = {p: k for k, p in enumerate(PAIRS)}
TRIOS = list(itertools.combinations(PLAYERS, 3))
CHOICES = {i: list(itertools.combinations([j for j in PLAYERS if j != i], 2)) for i in PLAYERS}


def block_stats(picks: dict[int, tuple[int, int]]) -> tuple[int, int | None, int]:
    """Return (mutual-pair bitmask, closed trio index or None, directed-pick bitmask)."""
    named = {(i, j) for i, pair in picks.items() for j in pair}
    mask = 0
    for (i, j), k in PAIR_INDEX.items():
        if (i, j) in named and (j, i) in named:
            mask |= 1 << k
    trio = None
    for t_idx, (a, b, c) in enumerate(TRIOS):
        if set(picks[a]) == {b, c} and set(picks[b]) == {a, c} and set(picks[c]) == {a, b}:
            assert trio is None, "two closed trios in one block is impossible"
            trio = t_idx
    directed = 0
    for i, pair in picks.items():
        for j in pair:
            directed |= 1 << (i * 5 + j)
    return mask, trio, directed


def enumerate_blocks():
    masks: Counter[int] = Counter()
    trios: Counter[int | None] = Counter()
    directed: Counter[int] = Counter()  # kept for completeness; one entry per configuration
    for combo in itertools.product(*(CHOICES[i] for i in PLAYERS)):
        picks = dict(zip(PLAYERS, combo))
        m, t, d = block_stats(picks)
        masks[m] += 1
        trios[t] += 1
        directed[d] += 1
    total = 6**5
    return (
        {m: Fraction(c, total) for m, c in masks.items()},
        {t: Fraction(c, total) for t, c in trios.items()},
        {d: Fraction(c, total) for d, c in directed.items()},
    )


def p_some_pair_mutual_in_all(masks: dict[int, Fraction], blocks: int) -> Fraction:
    """P(some pair is mutual in every one of `blocks` independent blocks), by inclusion-exclusion."""
    total = Fraction(0)
    for r in range(1, len(PAIRS) + 1):
        for subset in itertools.combinations(range(len(PAIRS)), r):
            s = sum(1 << k for k in subset)
            f = sum(p for m, p in masks.items() if m & s == s)  # P(block contains all pairs in S)
            total += (-1) ** (r + 1) * f**blocks
    return total


def monte_carlo(n: int, blocks: int, seed: int = 20261223) -> dict[str, float]:
    rng = random.Random(seed)
    hits_all = 0
    trio_all = 0
    pair_ge2_of4 = 0
    for _ in range(n):
        masks, trios = [], []
        for _b in range(blocks):
            picks = {i: rng.choice(CHOICES[i]) for i in PLAYERS}
            m, t, _ = block_stats(picks)
            masks.append(m)
            trios.append(t)
        inter = masks[0]
        for m in masks[1:]:
            inter &= m
        hits_all += inter != 0
        trio_all += trios[0] is not None and all(t == trios[0] for t in trios)
        if blocks >= 2:
            counts = Counter(k for m in masks for k in range(10) if m >> k & 1)
            pair_ge2_of4 += any(c >= 2 for c in counts.values())
    return {
        "some pair mutual in every block": hits_all / n,
        "same closed trio in every block": trio_all / n,
        "some pair mutual in >=2 blocks": pair_ge2_of4 / n,
    }


def main() -> None:
    masks, trios, directed = enumerate_blocks()
    p_mutual_specific = sum(p for m, p in masks.items() if m & 1)
    p_any_mutual = sum(p for m, p in masks.items() if m)
    print("Per block (exact):")
    print(f"  P(a given pair is mutual) = {p_mutual_specific} = {float(p_mutual_specific):.4f}")
    print(f"  P(at least one mutual pair) = {float(p_any_mutual):.4f}")
    p_trio = sum(p for t, p in trios.items() if t is not None)
    print(f"  P(some closed trio) = {p_trio} = {float(p_trio):.5f} (10/216)")

    print("\nTwo blocks (ten rounds), exact:")
    p2 = p_some_pair_mutual_in_all(masks, 2)
    print(f"  P(some pair mutual in both blocks) = {float(p2):.4f}   [proposal: 52%]")
    naive2 = 1 - (1 - Fraction(1, 16)) ** 10
    print(f"  (independence approximation 1-(15/16)^10 = {float(naive2):.4f})")
    p_trio2 = sum(p * p for t, p in trios.items() if t is not None)
    print(f"  P(the same closed trio in both blocks) = {p_trio2} = {float(p_trio2):.6f}"
          f" = {float(p_trio2) * 1e4:.2f} per 10,000   [proposal: ~2 per 10,000]")
    p_any_trio_both = p_trio * p_trio
    print(f"  P(a closed trio in both blocks, not necessarily the same) = {float(p_any_trio_both):.5f}")

    # Variant definitions, to locate the proposal's 52%.
    p_none = sum(p for m, p in masks.items() if m == 0)
    print("\n  Variant definitions over two blocks:")
    print(f"   (b) some pair mutual within at least one block (exact): {float(1 - p_none**2):.4f}")
    # (c) a fixed player (the final decision-maker) has a partner mutual with it in both blocks
    p_c = Fraction(0)
    for (m1, q1), (m2, q2) in itertools.product(masks.items(), masks.items()):
        inter = m1 & m2
        if any(inter >> PAIR_INDEX[p] & 1 for p in PAIRS if 0 in p):
            p_c += q1 * q2
    print(f"   (c) a fixed player has a partner mutual with it in both blocks (exact): {float(p_c):.4f}")
    # (a) some pair named each other at least once each over the game (blocks may differ): Monte Carlo
    rng = random.Random(7)
    n = 100_000
    hit = 0
    for _ in range(n):
        named = set()
        for _b in range(2):
            for i in PLAYERS:
                for j in rng.choice(CHOICES[i]):
                    named.add((i, j))
        hit += any((i, j) in named and (j, i) in named for i, j in PAIRS)
    print(f"   (a) some pair named each other at least once each, any blocks (MC, n={n}): {hit / n:.4f}")

    print("\nFour blocks (twenty rounds), exact:")
    p4 = p_some_pair_mutual_in_all(masks, 4)
    print(f"  P(some pair mutual in all four blocks) = {float(p4):.4f}   [proposal: 3.9%]")
    print(f"  (union bound 10/256 = {10 / 256:.4f})")
    p_trio4 = sum(p**4 for t, p in trios.items() if t is not None)
    print(f"  P(the same closed trio in all four blocks) = {float(p_trio4):.3e}")

    print("\nMonte Carlo cross-check (100,000 groups each):")
    for blocks in (2, 4):
        res = monte_carlo(100_000, blocks)
        print(f"  {blocks} blocks: " + "; ".join(f"{k} = {v:.4f}" for k, v in res.items()))


if __name__ == "__main__":
    main()
