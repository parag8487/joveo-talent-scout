# Talent Market Scout: how it works and why

A language model is good at reading messy text and bad at counting. So the model reads the
request, picks job titles, reads ads and explains results, while Python does every
calculation. A sentence with a number or a "most" that the computed facts do not support is
removed or replaced. The saved JSON holds every ad that was counted, and `--audit` recounts
the main figures with separate code.

## Architecture

A LangGraph `StateGraph` over plain typed data, with three routing decisions:

1. **Ask or go ahead.** The model says whether the role or place is ambiguous. Code checks
   whether one is missing.
2. **Enough ads or search again.** Under 30 relevant ads, it tries older ads, then the same job in
   the whole country, at most twice, and says so in the brief. Neighbouring jobs come last:
   adding them first made Apache Spark a top skill for a Data Analyst in Pune.
3. **Fan out.** Ads are read in parallel batches of 50 with `Send`, then merged.

Adzuna is a LangChain tool bound to the model, which decides how many pages each title gets.
Code keeps its calls to the planned place, because a search of the wrong city would produce a
brief that looks fine.

## Human in the loop

`clarify` calls `interrupt()`. The checkpointer saves the run under its thread id, and
`Command(resume=...)` continues it, even after a restart, since the state is on disk. Answers go
back through the same intake step, so a vague one can lead to a second question. After two
rounds the agent takes the likeliest reading and lists it as an assumption. An optional second
pause lets the user edit the search plan.

## Rules I chose

- **Confidence** follows sample size: High from 100 ads, Medium from 30. Every known problem, such
  as cut-off texts, costs a level.
- **Outlook** is Hard to fill with under 30 ads, or with 200 open ads at least half senior.
  One of those two pressures is Competitive, neither is Favourable. These limits are judgement.
- **The advertised title** is the requested one if 30 open ads use it. Going by volume alone
  recommended "Business Analyst" to someone hiring a Data Analyst.
- **Pay** uses the period in the text only if it belongs to the same amount, as Adzuna has often
  made the figure yearly already. Salaries guessed by Adzuna are left out. An employer's repeated
  pay counts once: nine Amazon ads with one range had squeezed the band.

## When things fail

| Failure | What happens |
|---|---|
| Rate limit, timeout, server error | Retries with waits, then goes on with the ads it has |
| Job search is down | No broadening, outlook "Unknown", reason at the top of the brief |
| Malformed model output | Asked again with the error, then a fallback model if set, then plain rules |
| Model skips ads or invents skills | Rules read skipped ads; skills not in the ad are dropped |
| Hourly, missing or absurd pay | Converted, or set aside and counted by reason |

## What I would do next

Let the model flag ads for a different job: matching titles by words counted veterinary nurses
as registered nurses, 9 of 50 ads in one run. Add a supply signal, because ads show only half
of the market. Check the outlook limits against how long roles really took to fill.
