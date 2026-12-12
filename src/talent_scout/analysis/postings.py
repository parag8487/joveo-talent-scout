"""Cleaning what the jobs API returns: ads seen before, off-topic ads and reposts."""

import re
import unicodedata
from typing import NamedTuple

from talent_scout.state import Posting

_SAME_WORD = {"sr": "senior", "jr": "junior"}
_SMALL_WORDS = {"a", "an", "and", "for", "in", "of", "the", "to", "with"}
# How much of an ad's text has to match for it to be a repost of another one.
_OPENING_CHARS = 120


class Cleaned(NamedTuple):
    """The ads to analyse, and where all the others went."""

    postings: list[Posting]
    off_topic: int
    reposts: int
    over_cap: int


def add_new(known: list[Posting], fetched: list[Posting]) -> list[Posting]:
    """The known ads plus the fetched ones we did not have yet, by id."""
    ids = {ad["id"] for ad in known}
    new = {ad["id"]: ad for ad in fetched if ad["id"] not in ids}
    return known + list(new.values())


def clean(ads: list[Posting], titles: list[str], cap: int) -> Cleaned:
    """Sort out every ad fetched so far, given all the titles searched so far.

    It starts over each time instead of adding to earlier counts. That way an ad that was
    off-topic is taken back in when its title is added to the search, and the counts
    always add up to the number of ads.
    """
    relevant = [ad for ad in ads if any(title_matches(t, ad["title"]) for t in titles)]
    kept, seen = [], set()
    for ad in relevant:
        fingerprint = _fingerprint(ad)
        if fingerprint not in seen:
            seen.add(fingerprint)
            kept.append(ad)
    return Cleaned(
        postings=kept[:cap],
        off_topic=len(ads) - len(relevant),
        reposts=len(relevant) - len(kept),
        over_cap=max(0, len(kept) - cap),
    )


def title_matches(searched: str, found: str) -> bool:
    """True if every word of the searched title is in the ad's title.

    "Data Analyst" accepts "Senior Data Analyst" but "Head Chef" does not accept "Commis
    Chef": a level only matters when the search names one.
    """
    wanted = _words(searched)
    return bool(wanted) and wanted <= _words(found)


def _words(text: str) -> set[str]:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    words = {_SAME_WORD.get(w, w) for w in re.findall(r"[\w+#]+", plain)}
    return {_singular(w) for w in words - _SMALL_WORDS}


def _singular(word: str) -> str:
    is_plural = len(word) > 3 and word.endswith("s") and not word.endswith("ss")
    return word[:-1] if is_plural else word


def _fingerprint(ad: Posting) -> tuple[str, ...]:
    """What stays the same when a job is posted again under a new id."""
    fields = (ad["title"], ad["company"], ad["location"], ad["description"][:_OPENING_CHARS])
    return tuple(" ".join(field.lower().split()) for field in fields)
