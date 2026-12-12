"""Command line entry point.

talent-scout "Data Analyst, Bangalore"
talent-scout "Engineer, Texas" --answers "Software" "Austin"
"""

import argparse
import logging
import os
import re
import sys
from pathlib import Path

from langgraph.graph.state import CompiledStateGraph

from talent_scout.audit import audit_file
from talent_scout.config import Settings, get_settings, missing_llm_key
from talent_scout.deps import make_deps
from talent_scout.graph import build_graph
from talent_scout.memory import open_memory
from talent_scout.nodes.clarify import NO_ANSWER
from talent_scout.render import to_markdown
from talent_scout.runner import RunStep, load_run, resume_run, start_run
from talent_scout.schemas.brief import Brief


def main(argv: list[str] | None = None) -> int:
    # Ad texts contain every kind of character, and Windows encodes redirected output in a
    # code page that cannot write them all.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")

    args = _parse_args(argv)
    if args.audit:
        return _audit(args.audit)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s %(message)s"
    )
    try:
        settings = get_settings()
        # Without a key every model call would fail, and a run that quietly falls back to
        # simple rules looks like a working one. Stop instead.
        if name := missing_llm_key(settings.llm_model):
            raise ValueError(f"{name} is not set. Add it to .env (see .env.example).")
        deps = make_deps(settings)
    except (ValueError, ImportError) as exc:
        _say(f"Cannot start: {exc}")
        return 2
    for note in startup_notes(settings):
        _say(note)

    with open_memory() as (checkpointer, store):
        graph = build_graph(deps, checkpointer, store)
        try:
            step = load_run(graph, args.resume) if args.resume else _start(graph, args)
        except ValueError as exc:
            _say(str(exc))
            return 2
        given = list(args.answers)
        while step.pause:
            try:
                answer = _ask(step.pause, given)
            except KeyboardInterrupt:
                _say(f"\nPaused. Go on later with: talent-scout --resume {step.thread_id}")
                return 130
            step = resume_run(graph, step.thread_id, answer, on_trace=_show_decision)

    brief = Brief.model_validate(step.state["brief"])
    print(to_markdown(brief))
    if args.out:
        _save(brief, args.out)
    return 0


def _audit(path: Path) -> int:
    try:
        checks = audit_file(path)
    except (OSError, ValueError, KeyError) as exc:
        _say(f"Cannot read {path} as a brief: {exc!r}")
        return 2
    for passed, line in checks:
        print(f"{'ok   ' if passed else 'WRONG'} {line}")
    failed = sum(not passed for passed, _ in checks)
    print(f"{failed} checks failed." if failed else f"All {len(checks)} checks passed.")
    return 1 if failed else 0


def _start(graph: CompiledStateGraph, args: argparse.Namespace) -> RunStep:
    return start_run(
        graph,
        args.request,
        review=args.review,
        currency=args.currency,
        on_trace=_show_decision,
    )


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


def _ask(pause: dict, given: list[str]) -> list[str] | dict:
    return _edit_plan(pause["plan"]) if pause["type"] == "plan_review" else _answer(pause, given)


def _edit_plan(plan: dict) -> dict:
    """Show the plan and take new titles and a new place. Enter keeps what is there."""
    _say("\nSearch plan (press Enter to keep a line):")
    edits = {}
    if titles := _read(f"  Titles [{', '.join(plan['titles'])}] > "):
        edits["titles"] = titles.split(",")
    if place := _read(f"  Place [{plan['where'] or 'whole country'}] > "):
        edits["where"] = place
    _say("")
    return edits


def _answer(pause: dict, given: list[str]) -> list[str]:
    """Put the questions to the user, after using up any answers given up front."""
    answers = []
    _say("\nBefore searching:")
    for question in pause["questions"]:
        _say(f"  {question}")
        if given:
            answers.append(given.pop(0))
            _say(f"  > {answers[-1]}")
            continue
        answers.append(_read("  > "))
        if not answers[-1]:
            _say(f"  {NO_ANSWER}")
    _say("")
    return answers


def _read(prompt: str) -> str:
    print(prompt, end="", file=sys.stderr, flush=True)
    try:
        return input().strip()
    except EOFError:  # run from a script, so nobody can answer
        return ""


def _show_decision(node: str, line: str) -> None:
    _say(f"  {node:<9} {line}")


def _save(brief: Brief, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    # Not after the request: the answers or an edited plan can lead to another place.
    name = re.sub(r"\W+", "-", f"{brief.role} {brief.place}".lower()).strip("-")[:60]
    for suffix, text in ((".json", brief.model_dump_json(indent=2)), (".md", to_markdown(brief))):
        path = folder / (name + suffix)
        path.write_text(text, encoding="utf-8", newline="\n")
        _say(f"Saved {path}")


def _say(text: str) -> None:
    """Progress and questions go to stderr, so that stdout holds nothing but the result."""
    print(text, file=sys.stderr, flush=True)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="talent-scout", description=__doc__.splitlines()[0])
    parser.add_argument(
        "request", nargs="?", help='a hiring request, such as "Data Analyst, Bangalore"'
    )
    parser.add_argument(
        "--answers", nargs="*", default=[], help="answers to the questions, in order"
    )
    parser.add_argument(
        "--review", action="store_true", help="approve or edit the search plan first"
    )
    parser.add_argument(
        "--currency",
        help="report pay in this currency, now and in later runs (USD, INR, ... or local)",
    )
    parser.add_argument("--resume", metavar="ID", help="go on with a run that was left paused")
    parser.add_argument("--out", type=Path, help="folder to save the brief in, as .json and .md")
    parser.add_argument("-v", "--verbose", action="store_true", help="show log messages")
    parser.add_argument(
        "--audit", type=Path, metavar="FILE", help="recount the figures in a saved .json brief"
    )
    args = parser.parse_args(argv)
    if sum(map(bool, (args.request, args.resume, args.audit))) != 1:
        parser.error("give a hiring request, --resume ID or --audit FILE")
    return args
