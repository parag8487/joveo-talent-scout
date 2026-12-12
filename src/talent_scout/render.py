"""The brief as Markdown."""

from talent_scout.schemas.brief import Brief, Insight, RunNotes

COUNT_LABELS = {
    "fetched": "rows fetched",
    "repeats": "returned by more than one search",
    "off_topic": "off-topic",
    "reposts": "reposts",
    "over_cap": "over the limit per run",
    "analysed": "analysed",
}


def to_markdown(brief: Brief) -> str:
    rec = brief.recommendation
    lines = [f"# {brief.role}, {brief.place}", "", brief.summary, ""]
    lines += [f"> {caveat}" + "  " for caveat in brief.caveats]

    lines += ["", "## Insights", ""]
    for insight in brief.insights:
        lines += _insight(insight)
    if not brief.insights:
        lines += ["None, because no relevant ads were found.", ""]

    lines += ["## Recommendation", "", f"- **Title:** {rec.title}. {rec.title_rationale}"]
    if band := rec.salary_band:
        lines.append(
            f"- **Salary band:** {band.currency} {band.low:,} to {band.high:,} a year, median "
            f"{band.median:,} ({band.basis}). {rec.salary_note}"
        )
    else:
        lines.append(f"- **Salary band:** {rec.salary_note}")
    lines.append(
        f"- **Top skills:** {', '.join(rec.top_skills) or 'too few ads name the same skill'}"
    )

    lines += ["", "## Hiring outlook", "", f"**{brief.outlook.label}.** {brief.outlook.reason}"]
    lines += ["", "## Run notes", "", *_run_notes(brief.run_notes)]
    if brief.run_notes.data_source == "adzuna":
        lines += ["", "Job ads by [Adzuna](https://www.adzuna.com)."]
    return "\n".join(lines) + "\n"


def _insight(insight: Insight) -> list[str]:
    lines = [f"### {insight.topic.capitalize()}", ""]
    if insight.text != insight.evidence:
        lines += [insight.text, ""]
    why = f". Lowered because {' and '.join(insight.doubts)}" if insight.doubts else ""
    tag = f"*{insight.confidence} confidence, based on {insight.ads} ads{why}.*"
    return [*lines, f"{insight.evidence} {tag}", ""]


def _run_notes(notes: RunNotes) -> list[str]:
    lines = ["**Questions asked**", ""]
    lines += [f"- {qa['question']} **{qa['answer']}**" for qa in notes.questions] or [
        "- No questions were needed."
    ]
    lines += ["", "**Where the ads went**", ""]
    lines += [f"- {count} {COUNT_LABELS[name]}" for name, count in notes.counts.items()]
    for heading, items in (
        ("Assumptions", notes.assumptions),
        ("Warnings", notes.warnings),
        ("What the agent did", notes.decisions),
    ):
        if items:
            lines += ["", f"**{heading}**", "", *(f"- {item}" for item in items)]
    return [*lines, "", f"Model: `{notes.model}`. Currency conversion: {notes.exchange_rates}."]
