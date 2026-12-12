"""Command line entry point.

talent-scout "Data Analyst, Bangalore"
talent-scout "Engineer, Texas" --answers "Software" "Austin"
"""

import argparse
import logging
import os
import sys

from talent_scout.config import Settings, get_settings, missing_llm_key
from talent_scout.deps import make_deps
from talent_scout.graph import build_graph
from talent_scout.nodes.clarify import NO_ANSWER
from talent_scout.runner import RunStep, resume_run, start_run


def main(argv: list[str] | None = None) -> int:
    # Ad texts contain every kind of character, and Windows encodes redirected output in a
    # code page that cannot write them all.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")

    args = _parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s %(message)s"
    )
    try:
        settings = get_settings()
        # Without a key every model call would fail, and a run that quietly falls back to
        # simple rules looks like a working one. Stop instead.
        if name := missing_llm_key(settings.llm_model):
            raise ValueError(f"{name} is not set. Add it to .env (see .env.example).")
        graph = build_graph(make_deps(settings))
    except (ValueError, ImportError) as exc:
        _say(f"Cannot start: {exc}")
        return 2
    for note in startup_notes(settings):
        _say(note)

    given = list(args.answers)
    step = start_run(graph, args.request, on_trace=_show_decision)
    while step.pause:
        step = resume_run(graph, step.thread_id, _ask(step.pause, given), on_trace=_show_decision)
    print(_summary(step))
    return 0


def startup_notes(settings: Settings) -> list[str]:
    """What a user should know about where this run gets its answers from."""
    notes = [f"Model: {settings.llm_model}"]
    server = os.getenv("ANTHROPIC_BASE_URL", "")
    if settings.llm_model.startswith("anthropic:") and server and "anthropic.com" not in server:
        notes.append(f"Claude calls go to {server}, because ANTHROPIC_BASE_URL is set.")
    if settings.use_offline_jobs:
        notes.append("Jobs: made-up postings. Add Adzuna keys to .env for real ones.")
    else:
        notes.append("Jobs: Adzuna")
    return notes


def _ask(pause: dict, given: list[str]) -> list[str]:
    """Put the questions to the user, after using up any answers given up front."""
    answers = []
    _say("\nBefore searching:")
    for question in pause["questions"]:
        _say(f"  {question}")
        if given:
            answers.append(given.pop(0))
            _say(f"  > {answers[-1]}")
            continue
        try:
            print("  > ", end="", file=sys.stderr, flush=True)
            answers.append(input())
        except EOFError:  # run from a script, so nobody can answer
            answers.append("")
            _say(NO_ANSWER)
    _say("")
    return answers


def _show_decision(node: str, line: str) -> None:
    _say(f"  {node:<9} {line}")


def _summary(step: RunStep) -> str:
    request, postings = step.state["request"], step.state["postings"]
    place = request["location"] or request["location_scope"]
    lines = [f"\n{request['role']}, {place}: {len(postings)} relevant ads, for example"]
    lines += [f"  {p['title']}, {p['company']} ({p['created']})" for p in postings[:5]]
    return "\n".join(lines)


def _say(text: str) -> None:
    """Progress and questions go to stderr, so that stdout holds nothing but the result."""
    print(text, file=sys.stderr, flush=True)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="talent-scout", description=__doc__.splitlines()[0])
    parser.add_argument("request", help='a hiring request, such as "Data Analyst, Bangalore"')
    parser.add_argument(
        "--answers", nargs="*", default=[], help="answers to the questions, in order"
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="show log messages")
    return parser.parse_args(argv)
