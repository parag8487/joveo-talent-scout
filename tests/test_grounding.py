import pytest

from talent_scout.analysis.grounding import is_grounded, is_vague

EVIDENCE = (
    "55 of 150 ads (37%) state pay. The median is INR 950,000 a year and the middle half is "
    "between INR 700,000 and INR 1,400,000. Civil 3D is asked for in two of them."
)


@pytest.mark.parametrize(
    "text",
    [
        "Pay is stated in 37% of ads.",
        "Only 37 percent of ads state pay.",
        "Expect to offer around ₹9.5 lakh.",
        "The median is INR 950k, rising to INR 1.4M.",
        "The middle half of offers is worth matching.",
        "Civil 3D is a common ask, and k8s is not.",
        "One of the clearest gaps is how few ads state pay.",
        "Two of them ask for it.",
    ],
)
def test_numbers_from_the_evidence_pass(text):
    assert is_grounded(text, EVIDENCE)


@pytest.mark.parametrize(
    "text",
    [
        "Pay is stated in 73% of ads.",
        "Expect to offer INR 57.",
        "The median is 37.",
        "About 950,000 ads are open.",
        "Two thirds of ads hide pay.",
        "Roughly a quarter of ads ask for it.",
        "Employers pay twice the national rate.",
        "Nine employers dominate.",
        "Pay grew by 12.5% last year.",
        "Dozens of employers are hiring.",
        "Most ads want a senior.",
        "All open ads use this title.",
    ],
)
def test_numbers_from_nowhere_fail(text):
    assert not is_grounded(text, EVIDENCE)


def test_vague_shares_are_spotted():
    assert is_vague("Most roles need experience.")
    assert is_vague("None of them state pay.")
    assert is_vague("Expect mostly senior ads at 38%.")
    assert is_vague("The majority are senior.")
    assert not is_vague("Overall, 37% of ads state pay, the almost usual picture.")
