"""Measure the one decision that is left to the model: ask a question, or go ahead?

python -m evals.ask_or_skip

Runs the intake step on labelled requests with the model from `.env`. The labels are one
person's opinion of when a recruiter would want to be asked. Only the number of questions is
compared, so read the questions too.

Some requests use the same words as the examples in the prompt. The held-out ones do not,
and their score says more about a request nobody has tried yet.
"""

import json
import sys
import time
from collections import Counter
from pathlib import Path

from talent_scout.config import get_settings, missing_llm_key
from talent_scout.deps import Deps, make_deps
from talent_scout.nodes.intake import intake

CASES = Path(__file__).with_name("requests.json")
PAUSE_S = 5  # free plans allow about 15 requests a minute


def load_cases() -> list[dict]:
    return json.loads(CASES.read_text(encoding="utf-8"))


def score(cases: list[dict], deps: Deps, pause: float = 0) -> list[dict]:
    """Right if it asked when it should have, and stayed quiet when it should not."""
    results = []
    for case in cases:
        result = intake({"raw_request": case["request"]}, deps)
        asked, expected = result["questions"], case["ask"]
        if len(asked) == len(expected):
            verdict = "right"
        else:
            verdict = "missed" if len(asked) < len(expected) else "needless"
        if result["warnings"]:
            verdict = "model failed"
        results.append(
            {
                "request": case["request"],
                "asked": asked,
                "verdict": verdict,
                "held_out": case.get("held_out", False),
            }
        )
        time.sleep(pause)
    return results


def main() -> int:
    settings = get_settings()
    if name := missing_llm_key(settings.llm_model):
        print(f"{name} is not set. Add it to .env (see .env.example).")
        return 2
    results = score(load_cases(), make_deps(settings), PAUSE_S)
    for result in results:
        print(f"{result['verdict']:<13} {result['request']}")
        for question in result["asked"]:
            print(f"{'':<13}   asked: {question}")
    print(f"\n{settings.llm_model}")
    for label, held_out in (("not held out", False), ("held out", True)):
        verdicts = Counter(r["verdict"] for r in results if r["held_out"] == held_out)
        print(f"{label:<14} {dict(verdicts)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
