# Talent Market Scout: how it works and why

A language model is good at reading messy text and bad at counting. So the model reads the
request, picks job titles, reads ads and explains results, while Python does every
calculation. A sentence with a figure the facts do not contain is removed or replaced. The
saved JSON holds every ad that was counted, and `--audit` recounts the figures with separate code.

## Architecture

A LangGraph `StateGraph` over plain typed data, so a paused run can be saved as it is. Fields
that several nodes or parallel batches add to have an append reducer; all others are replaced.
Three routing decisions are edges in the graph:

1. **Ask or go ahead.** The model says whether the role or place is ambiguous. Code checks
   whether one is missing.
2. **Enough ads or search again.** Under 30 relevant ads it tries older ads, then the whole
   country, at most twice. Neighbouring jobs come last: adding them first made Apache Spark a
   top skill for a Data Analyst in Pune.
3. **Fan out.** Ads are read in parallel batches of 50 with `Send`, then merged.

Adzuna is a LangChain tool bound to the model, which decides how many pages each title gets.
Code keeps the calls to the planned place and sets a minimum for the requested title.

Confidence follows sample size: High from 100 ads, Medium from 30, and every known problem costs
a level. The outlook is Hard to fill with under 30 ads, or with 200 open ads at least half of them
senior. One of those two pressures is Competitive, neither is Favourable.

## Human in the loop

`clarify` calls `interrupt()`. The checkpointer saves the run under its thread id, and
`Command(resume=...)` continues it, even after a restart, since the state is on disk. Answers go
back through the same intake step, so a vague one can lead to a second question. After two
rounds the agent takes the likeliest reading and lists it as an assumption. An optional second
pause lets the user edit the search plan.

## Failure modes

What it gets wrong, and why:

- **It measures only demand.** Ads do not show how many candidates exist, so "Favourable" means
  little competition, not plenty of talent.
- **The outlook has hard edges.** I chose the limits by judgement. Austin software engineers are
  Hard to fill at 54% senior ads and would be Competitive at 49%.
- **Skills rest on few ads.** Adzuna cuts texts at 500 characters. Only 12 of 66 Bangalore ads
  named a skill, and the model can read the same ad differently in two runs.
- **Titles are matched by words.** 9 of 50 "Registered Nurse" ads were for veterinary nurses.
- **Pay is patchy.** 5 of 66 Bangalore ads state it. Pay written only in the text is missed, and
  an employer posting under two names counts twice.
- **The number check does not check logic.** A wrong conclusion from right figures passes, so the
  computed evidence is printed under each insight.

What it survives: rate limits and outages (retries, then goes on with what it has and says so),
malformed model output (asked again, then a fallback model, then plain rules), and hourly,
missing or absurd pay (converted, or set aside and counted).

## What's next

Let the model flag ads for a different job, which would fix the nurses. Add a supply signal, such
as candidate numbers per region. Check the outlook limits against how long roles really took to
fill.
