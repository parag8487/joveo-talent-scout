"""Check that the model's sentences contain no number that we did not compute."""

import re
from collections.abc import Iterator

_WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()
_NUMBER_WORDS = {word: float(n) for n, word in enumerate(_WORDS) if word != "one"}
# Claims about size without a figure. They pass only if the evidence uses the same word.
_LOOSE_AMOUNTS = re.compile(
    r"\b(half|thirds?|quarters?|twice|doubled?|tripled?|dozens?|hundreds|thousands"
    r"|millions)\b"
)
# A share without a figure. "Most roles need experience" can be wrong without any number in it.
_VAGUE = re.compile(r"\b(most|mostly|majority|all|every|none)\b")
_SCALE = {"k": 1e3, "thousand": 1e3, "lakh": 1e5, "lakhs": 1e5, "lpa": 1e5, "crore": 1e7,
          "m": 1e6, "million": 1e6}  # fmt: skip
_MONEY = r"[$£€₹]|\b(?:aud|brl|cad|chf|eur|gbp|inr|mxn|nzd|pln|sgd|usd|zar|rs\.?)"
# A digit inside a word, as in "k8s" or "3D", belongs to a name and is not a figure.
_NUMBER = re.compile(
    rf"(?P<money>{_MONEY})?\s*(?<![\w.,])(?P<value>\d[\d,]*(?:\.\d+)?)"
    rf"\s*(?P<scale>(?:{'|'.join(_SCALE)})\b)?(?![a-z0-9])\s*(?P<percent>%|percent\b)?"
)


def is_grounded(text: str, evidence: str) -> bool:
    """True if every number in the text is in the evidence, with the same unit.

    It catches invented figures. It cannot catch a wrong conclusion drawn from right ones,
    which is why the evidence is printed next to each insight.
    """
    return set(_figures(text)) <= set(_figures(evidence)) and _loose(text) <= _loose(evidence)


def is_vague(text: str) -> bool:
    return bool(_VAGUE.search(text.lower()))


def _loose(text: str) -> set[str]:
    text = text.lower()
    return {*_LOOSE_AMOUNTS.findall(text), *_VAGUE.findall(text)}


def _figures(text: str) -> Iterator[tuple[str, float]]:
    """("money", 950000.0), ("percent", 37.0) or ("count", 55.0) for each number."""
    text = text.lower()
    for match in _NUMBER.finditer(text):
        value = float(match["value"].replace(",", "")) * _SCALE.get(match["scale"] or "", 1)
        unit = "percent" if match["percent"] else "money" if match["money"] else "count"
        yield unit, round(value, 2)
    for word in re.findall(r"[a-z]+", text):
        if word in _NUMBER_WORDS:
            yield "count", _NUMBER_WORDS[word]
