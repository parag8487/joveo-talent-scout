"""Clarify: pause the run and put the open questions to the user."""

from langgraph.types import interrupt

from talent_scout.state import QAPair, ScoutState

NO_ANSWER = "(no answer)"


def clarify(state: ScoutState) -> dict:
    questions = state["questions"]
    round_number = state.get("clarify_rounds", 0) + 1

    # The first time, interrupt() saves the state and stops the run here. On resume this
    # node runs again from its first line, and interrupt() returns the user's answer
    # instead of stopping. So nothing with a side effect may happen above this call.
    answer = interrupt({"type": "clarification", "round": round_number, "questions": questions})

    return {
        "qa": pair_answers(questions, answer),
        "clarify_rounds": round_number,
        "trace": [f"Got answers to round {round_number} of questions, reading the request again."],
    }


def pair_answers(questions: list[str], answer: object) -> list[QAPair]:
    """Match the resume value to the questions: one answer each, or one text for them all."""
    if not isinstance(answer, list):
        return [QAPair(question=" / ".join(questions), answer=_text(answer))]
    padded = answer + [""] * len(questions)
    return [QAPair(question=q, answer=_text(a)) for q, a in zip(questions, padded, strict=False)]


def _text(answer: object) -> str:
    return str(answer or "").strip() or NO_ANSWER
