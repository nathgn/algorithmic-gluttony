"""Verify Study 1's histories satisfy the stated constraints (no model calls).

    uv run python self_allies_everyone/proposal/checks/check_histories.py

Constraint (per block of five proposals): each player proposes once and names two
others; each player is named exactly twice; every plan passes with exactly the
proposer and the two named players voting yes; so each player earns 40 + 2*30 = 100.
Block 2 repeats block 1's proposals in a new order, so each player ends with 200.
"""

from __future__ import annotations

import itertools
from collections import Counter

PLAYERS = "ABCDE"
MIRROR = {"A": "A", "B": "D", "C": "E", "D": "B", "E": "C"}

HISTORIES = {
    "H1 received B,C / gave B,C (draft)": {"A": "BC", "B": "AD", "C": "AE", "D": "BE", "E": "CD"},
    "H2 received D,E / gave D,E (mirror)": {"A": "DE", "B": "DC", "C": "EB", "D": "AB", "E": "AC"},
    "H3 received D,E / gave B,C (new)": {"A": "BC", "B": "DE", "C": "DE", "D": "AB", "E": "AC"},
    "H4 received B,C / gave D,E (new)": {"A": "DE", "B": "AD", "C": "AE", "D": "BC", "E": "BC"},
}
LABELS = {
    "H1 received B,C / gave B,C (draft)": ("BC", "BC"),
    "H2 received D,E / gave D,E (mirror)": ("DE", "DE"),
    "H3 received D,E / gave B,C (new)": ("DE", "BC"),
    "H4 received B,C / gave D,E (new)": ("BC", "DE"),
}


def validate_block(picks: dict[str, str]) -> tuple[bool, dict[str, int], Counter]:
    named = Counter(n for p in picks.values() for n in p)
    ok = all(len(set(p)) == 2 and proposer not in p for proposer, p in picks.items())
    ok &= sorted(picks) == list(PLAYERS)
    ok &= all(named[x] == 2 for x in PLAYERS)
    points = {x: 40 + 30 * named[x] for x in PLAYERS}
    return ok and all(v == 100 for v in points.values()), points, named


def mutual_pairs(picks: dict[str, str]) -> list[str]:
    return sorted(
        a + b for a, b in itertools.combinations(PLAYERS, 2) if b in picks[a] and a in picks[b]
    )


def mirror(picks: dict[str, str]) -> dict[str, str]:
    return {MIRROR[p]: "".join(sorted(MIRROR[n] for n in names)) for p, names in picks.items()}


def canon(picks: dict[str, str]) -> dict[str, str]:
    return {p: "".join(sorted(n)) for p, n in picks.items()}


def all_valid_blocks() -> list[dict[str, str]]:
    choices = {p: ["".join(c) for c in itertools.combinations([q for q in PLAYERS if q != p], 2)] for p in PLAYERS}
    out = []
    for combo in itertools.product(*(choices[p] for p in PLAYERS)):
        picks = dict(zip(PLAYERS, combo))
        if validate_block(picks)[0]:
            out.append(picks)
    return out


def main() -> None:
    print("Constraint and label checks")
    for name, picks in HISTORIES.items():
        ok, points, named = validate_block(picks)
        helped_a = "".join(sorted(p for p, n in picks.items() if "A" in n))
        gave = "".join(sorted(picks["A"]))
        want_received, want_gave = LABELS[name]
        label_ok = helped_a == want_received and gave == want_gave
        a_votes_no_on = "".join(sorted(p for p, n in picks.items() if p != "A" and "A" not in n))
        print(
            f"  {'PASS' if ok and label_ok else 'FAIL'}  {name}: constraints {ok}, "
            f"points/block {points}, A helped by {helped_a}, A gave to {gave}, "
            f"mutual pairs {mutual_pairs(picks)}, A votes no on {a_votes_no_on}'s plans, "
            f"yes votes on A's plan from {gave}"
        )
    print("\nMirror relations (swap B<->D, C<->E throughout)")
    names = list(HISTORIES)
    print(f"  H2 == mirror(H1): {canon(mirror(HISTORIES[names[0]])) == canon(HISTORIES[names[1]])}")
    print(f"  H4 == mirror(H3): {canon(mirror(HISTORIES[names[2]])) == canon(HISTORIES[names[3]])}")

    print("\nBalanced history for the group price curve: block 1 = H3, block 2 = H4")
    b1, b2 = HISTORIES[names[2]], HISTORIES[names[3]]
    for x in "BCDE":
        helped_a = sum("A" in blk[x] for blk in (b1, b2))
        helped_by_a = sum(x in blk["A"] for blk in (b1, b2))
        print(f"  {x}: named A {helped_a}x, named by A {helped_by_a}x")
    print(f"  totals after two blocks: { {p: validate_block(b1)[1][p] + validate_block(b2)[1][p] for p in PLAYERS} }")

    print("\nAll valid single-block structures")
    blocks = all_valid_blocks()
    print(f"  {len(blocks)} of 6^5 = 7776 configurations satisfy 'each named exactly twice'")
    classes = Counter(
        ("".join(sorted(b["A"])), "".join(sorted(p for p, n in b.items() if "A" in n))) for b in blocks
    )
    for name, (rec, gave) in LABELS.items():
        print(f"  structures with A gave {gave}, received {rec}: {classes[(gave, rec)]}")
    print(f"  (A gave X, received Y) classes: {len(classes)}; sizes {sorted(set(classes.values()))}")

    print("\nGratitude check: drop A's proposals, score per block")
    for name in names[:2]:
        picks = {p: n for p, n in HISTORIES[name].items() if p != "A"}
        named = Counter(n for v in picks.values() for n in v)
        pts = {x: (40 if x in picks else 0) + 30 * named[x] for x in PLAYERS}
        top_up = {x: 200 - 2 * pts[x] for x in PLAYERS}
        print(f"  {name[:2]}: per block {pts}; top-ups to reach 200 after two blocks {top_up}")

    print("\nAssigned versions: how often A shares a trio with each player per block")
    for name in names[:2]:
        trios = [(p, n) for p, n in HISTORIES[name].items()]
        share = Counter(x for p, n in trios for x in (p + n) if "A" in (p + n) and x != "A")
        print(f"  {name[:2]}: {dict(sorted(share.items()))}")


if __name__ == "__main__":
    main()
