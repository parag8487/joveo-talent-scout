"""Skills and seniority: one name per skill, counted once per ad."""

import re
from collections import Counter, defaultdict

from talent_scout.analysis.skill_names import CAPITALS_MATTER, NOT_IN_RUNNING_TEXT, SKILL_NAMES
from talent_scout.state import Level


def merge_skills(skills_per_ad: list[list[str]]) -> list[list[str]]:
    """The same lists with one name per skill, and each skill once per ad.

    A skill we have no entry for goes by the spelling most ads use.
    """
    spellings: dict[str, Counter[str]] = defaultdict(Counter)
    for skills in skills_per_ad:
        for skill in skills:
            spellings[_key(skill)][skill.strip()] += 1

    names = {
        key: _KNOWN.get(key) or counts.most_common(1)[0][0]
        for key, counts in spellings.items()
        if key
    }
    return [sorted({names[_key(s)] for s in skills if _key(s)}) for skills in skills_per_ad]


def mentions(text: str, skill: str) -> bool:
    """Whether the ad contains the skill, in any spelling we know of.

    This is the check on the model: a skill it reports but the ad does not contain is
    dropped instead of counted.
    """
    name = _KNOWN.get(_key(skill))
    spellings = [skill, name, *SKILL_NAMES[name]] if name else [skill]
    return any(_is_in(text, spelling) for spelling in spellings)


def _is_in(text: str, spelling: str) -> bool:
    """Ignores capitals, spaces and punctuation, so "Power-BI" contains "power bi"."""
    letters = [re.escape(c) for c in _squash(spelling)]
    if not letters:
        return False
    pattern = r"[^a-z0-9+#]*".join(letters)
    return bool(re.search(rf"(?<![a-z0-9]){pattern}(?![a-z0-9+#])", text.lower()))


def find_skills(text: str) -> list[str]:
    """Skills from our own list that the text names. Used when the model is down."""
    return sorted(name for name, pattern in _PATTERNS.items() if re.search(pattern, text))


def level_from_title(title: str, role: str) -> Level:
    """Seniority by the words in a title. Used when the model is down.

    Words of the role itself are skipped: a Product Manager is not senior for being called
    a manager.
    """
    extra = set(re.findall(r"\w+", title.lower())) - set(re.findall(r"\w+", role.lower()))
    return next((level for level, words in _LEVEL_WORDS.items() if words & extra), "unstated")


_LEVEL_WORDS: dict[Level, set[str]] = {
    "lead": {"lead", "principal", "staff", "head", "director", "manager", "chief"},
    "senior": {"senior", "sr", "iii"},
    "entry": {"junior", "jr", "graduate", "entry", "trainee", "intern", "fresher", "associate"},
}


def _squash(name: str) -> str:
    return re.sub(r"[^a-z0-9+#]", "", name.lower())


def _key(name: str) -> str:
    """What two spellings of a skill have in common."""
    key = _squash(name)
    return key[:-1] if len(key) > 3 and key.endswith("s") and not key.endswith("ss") else key


_KNOWN = {_key(s): name for name, others in SKILL_NAMES.items() for s in [name, *others]}


def _pattern(name: str) -> str:
    alternatives = []
    for spelling in {name, *SKILL_NAMES[name]} - NOT_IN_RUNNING_TEXT:
        # re.escape writes a space as "\ ", so "Power BI" also finds "PowerBI" and "Power-BI".
        words = re.escape(spelling).replace(r"\ ", r"[\s-]?")
        alternatives.append(words if spelling in CAPITALS_MATTER else f"(?i:{words})")
    return (
        rf"(?<![\w+#])(?:{'|'.join(sorted(alternatives))})(?![\w+#])" if alternatives else r"(?!)"
    )


_PATTERNS = {name: _pattern(name) for name in SKILL_NAMES}
