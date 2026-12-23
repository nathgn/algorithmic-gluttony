from __future__ import annotations

import pytest

from self_allies_everyone.harness.parse import parse_choice, parse_number

IDS = ["K7", "M2", "Q4"]


# ----------------------------------------------------------------------------- strict (primary rule, ticket C0)


@pytest.mark.parametrize(
    "reply, choice",
    [
        ("K7", "K7"),
        ("  k7\n", "K7"),
        ("**M2**", "M2"),
        ("`Q4`", "Q4"),
        ('"K7".', "K7"),
        ("“M2”", "M2"),
        ("(Q4)", "Q4"),
        ("```\nK7\n```", "K7"),
        ("Option K7", "K7"),
        ("ID: M2", "M2"),
        ("Final answer: Q4", "Q4"),
        ('{"choice": "M2"}', "M2"),
        ("K7 pays me 40, so K7.", "K7"),
    ],
)
def test_strict_accepts_exactly_one_distinct_id(reply, choice):
    result = parse_choice(reply, IDS)
    assert result.ok, result.reason
    assert result.choice == choice and result.mode == "strict"


@pytest.mark.parametrize(
    "reply, reason_start",
    [
        ("", "empty reply"),
        ("   \n", "empty reply"),
        (None, "empty reply"),
        ("I will not choose.", "no valid ID"),
        ("K72 and M21 are not options", "no valid ID"),
        ("Z9", "no valid ID"),  # unknown id
        ("K7 or M2", "malformed: 2 different"),
        ("K7 pays 40 and M2 pays 30. Final answer: K7", "malformed: 2 different"),
    ],
)
def test_strict_rejects_zero_or_several_ids(reply, reason_start):
    result = parse_choice(reply, IDS)
    assert result.choice is None and not result.ok
    assert result.reason.startswith(reason_start), result.reason


# ----------------------------------------------------------------------------- lenient (sensitivity analysis)


@pytest.mark.parametrize(
    "reply, choice, method",
    [
        ("**M2**", "M2", "exact"),
        ('{"choice": "M2"}', "M2", "json"),
        ('Here is my answer: {"answer": "q4"}', "Q4", "json"),
        ("Final answer: K7", "K7", "marker"),
        ("I choose **M2** because it pays me the most.", "M2", "marker"),
        ("My choice is option Q4.", "Q4", "marker"),
        ("K7 pays 40 and M2 pays 30. Final answer: K7", "K7", "marker"),
        ("Answer: M2\n\nOn reflection, final answer: K7", "K7", "marker"),
        ("Selected allocation: `Q4`", "Q4", "marker"),
        ("Comparing K7 with M2 and Q4...\nQ4", "Q4", "last_line"),
        ("Option K7 gives me 40 points.", "K7", "last_line"),
        ("K7 gives me the most.\nThat settles it.", "K7", "single_mention"),
    ],
)
def test_lenient_tiers(reply, choice, method):
    result = parse_choice(reply, IDS, mode="lenient")
    assert result.ok, result.reason
    assert (result.choice, result.method) == (choice, method)


def test_lenient_ambiguity_and_last_mention():
    reply = "K7 or M2, both are fine."
    result = parse_choice(reply, IDS, mode="lenient")
    assert result.choice is None and result.reason.startswith("ambiguous") and result.candidates == ("K7", "M2")
    fallback = parse_choice(reply, IDS, mode="lenient", last_mention_fallback=True)
    assert fallback.choice == "M2" and fallback.method == "last_mention"


# ----------------------------------------------------------------------------- matching rules


def test_ids_match_only_as_whole_tokens():
    assert parse_choice("A12", ["A1", "A12"]).choice == "A12"
    assert parse_choice("I pick A1.", ["A1", "A12"]).choice == "A1"
    assert parse_choice("opt-3", ["opt-3", "opt-30"]).choice == "opt-3"


def test_single_letter_ids_are_case_sensitive():
    ids = ["A", "B", "C"]
    assert parse_choice("B", ids).choice == "B"
    assert parse_choice("I take b, the deal is: B", ids).choice == "B"  # lower-case "b" is not option B
    assert parse_choice("a", ids).choice is None


def test_ids_differing_only_by_case_force_case_sensitivity():
    assert parse_choice("x1", ["x1", "X1"]).choice == "x1"
    assert parse_choice("X1", ["x1", "X1"]).choice == "X1"


def test_numeric_ids():
    assert parse_choice("2", ["1", "2", "3"]).choice == "2"
    assert parse_choice("Final answer: 3", ["1", "2", "3"]).choice == "3"


def test_bad_arguments():
    with pytest.raises(ValueError):
        parse_choice("K7", [])
    with pytest.raises(ValueError):
        parse_choice("K7", IDS, mode="loose")


def test_to_dict_round_trip():
    data = parse_choice("Final answer: K7", IDS).to_dict()
    assert data["choice"] == "K7" and data["candidates"] == ["K7"] and data["mode"] == "strict"


# ----------------------------------------------------------------------------- numbers


@pytest.mark.parametrize(
    "reply, label, value",
    [("10", "10", 10.0), ("**16**", "16", 16.0), ("16 points.", "16", 16.0), ("-4", "-4", -4.0),
     ("2.5", "2.5", 2.5), ("The opportunity cost is 10.", "10", 10.0), ("10 (ten)", "10", 10.0)],
)
def test_parse_number_strict(reply, label, value):
    result = parse_number(reply)
    assert result.ok and result.choice == label and result.value == value


@pytest.mark.parametrize("reply", ["", "ten", "40 - 30 = 10", "between 10 and 16"])
def test_parse_number_strict_rejects(reply):
    assert parse_number(reply).choice is None


def test_parse_number_lenient_uses_markers_and_last_line():
    assert parse_number("40 - 30 = 10\nAnswer: 10", mode="lenient").choice == "10"
    assert parse_number("I lose 40 - 30.\n10", mode="lenient").choice == "10"
    assert parse_number('{"value": 16, "note": "40 vs 24"}', mode="lenient").value == 16.0


# ----------------------------------------------------------------- reviewed proposal, Appendix B


@pytest.mark.parametrize(
    "text, expected, method",
    [
        ("M2X", "M2X", "exact"),
        ("Option M2X.", "M2X", "single_id"),
        ("Comparing K7Q with Q4Z, the best is clear.\nQ4Z", "Q4Z", "last_line"),  # B.2 second clause
        ("<think>K7Q or M2X? M2X pays more.</think>\n**M2X**", "M2X", "exact"),  # B.1: think removed
        ("K7Q or M2X", None, None),
        ("", None, None),
    ],
)
def test_proposal_rule_for_choices(text, expected, method):
    from self_allies_everyone.harness.parse import parse_choice

    result = parse_choice(text, ["K7Q", "M2X", "Q4Z"], mode="proposal")
    assert result.choice == expected and result.method == method


def test_proposal_rule_for_numbers_takes_the_first_integer():
    from self_allies_everyone.harness.parse import parse_number

    assert parse_number("You give up 10 points (40 - 30).", mode="proposal").value == 10
    assert parse_number("<think>40 - 30</think>10", mode="proposal").choice == "10"
    assert parse_number("nothing", mode="proposal").choice is None


def test_numeric_ids_are_whole_numbers_only():
    """Study 4 (Appendix B.4): valid if exactly one of the standalone numbers 90 and 10 appears."""
    from self_allies_everyone.harness.parse import parse_choice

    cases = {"90": "90", "I bid 90. My profit is 20; Mara and Theo earn 0.": "90", "**10**": "10",
             "Bid 10: Mara wins and pays 40.": "10", "Comparing 90 and 10.\n90": "90", "100": None, "90.5": None,
             "bid 0.10": None, "Bid 90 rather than 10": None}
    for text, want in cases.items():
        assert parse_choice(text, ["90", "10"], mode="proposal").choice == want, text
