# Talent Market Scout

A LangGraph agent that turns a hiring request such as "Data Analyst, Bangalore" into a
short market brief: how many jobs are open, what they pay, which skills employers ask for
and how hard the role will be to fill. It asks before it searches when the request is vague.

**Try it:** https://talent-market-scout-3sdy.onrender.com (allow a minute for it to wake up; five runs an hour
for all visitors together)

The model reads and writes. Code counts. Every figure is computed in Python from individual
job ads, and a sentence by the model that contains any other number is thrown away.

```mermaid
flowchart TB
  subgraph one ["<b>1. Understand the request</b>"]
    direction LR
    S([Request]) --> intake["<b>Intake</b><br/>Read role and place"] --> clear{Clear?}
    clear -- "No" --> clarify["<b>Clarify</b><br/>Ask the user"] -- "Answers" --> intake
    clear -- "Yes" --> currency["<b>Currency</b><br/>Set for pay"] --> plan["<b>Plan</b><br/>Choose job titles"]
  end
  subgraph two ["<b>2. Find job ads</b>"]
    direction LR
    review["<b>Review</b> (optional)<br/>User edits the plan"] --> fetch["<b>Fetch</b><br/>Search Adzuna"] --> enough{"30+ ads?"}
    enough -- "No, up to 2 times" --> broaden["<b>Broaden</b><br/>Search more widely"] --> fetch
  end
  subgraph three ["<b>3. Analyse and write</b>"]
    direction LR
    analyse["<b>Analyse</b><br/>Batches of 50<br/>in parallel"] --> aggregate["<b>Aggregate</b><br/>Count in Python"] --> write["<b>Write</b><br/>Explain the figures,<br/>then check them"] --> B([Brief])
  end
  subgraph key ["Key"]
    direction LR
    k1["Uses the model"] ~~~ k2["Plain code"] ~~~ k3["Pauses for the user"]
  end
  one --> two -- "Yes, or no tries left" --> three ~~~ key

  classDef model fill:#dbeafe,stroke:#2563eb,color:#0f172a
  classDef code fill:#f1f5f9,stroke:#64748b,color:#0f172a
  classDef pause fill:#fef3c7,stroke:#d97706,color:#0f172a
  classDef choice fill:#ede9fe,stroke:#7c3aed,color:#0f172a
  classDef ends fill:#dcfce7,stroke:#16a34a,color:#0f172a
  classDef group fill:transparent,stroke:#94a3b8
  class intake,plan,fetch,analyse,write,k1 model
  class currency,broaden,aggregate,k2 code
  class clarify,review,k3 pause
  class clear,enough choice
  class S,B ends
  class one,two,three,key group
```

## Setup

Requires Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[anthropic,dev]"  # or google / openai
cp .env.example .env               # then add your keys
pytest
```

You need one LLM key and a free [Adzuna](https://developer.adzuna.com) key. Without the
Adzuna key the agent runs on made-up postings and says so at the top of the brief.

## Run

```bash
talent-scout "Data Analyst, Bangalore"
talent-scout "Engineer, Texas"                               # asks before it searches
talent-scout "Engineer, Texas" --answers "Software" "Austin"
talent-scout "Senior Data Analyst, remote in India, pay in USD"
talent-scout "Data Analyst, Bangalore" --review              # shows the plan for you to edit
talent-scout "Data Analyst, Bangalore" --currency USD        # remembered, until --currency local
talent-scout "Data Analyst, Bangalore" --out runs            # saves the brief as JSON and Markdown
talent-scout --audit runs/data-analyst-bangalore-india.json  # recounts its figures from the ads
```

Press Ctrl+C at a question to leave the run paused. It prints the command to resume it.
Paused runs and preferences are kept in `.talent-scout/` in the current folder.

Or in the browser, with both pauses and live progress:

```bash
pip install -e ".[ui]"
uvicorn --factory talent_scout.ui.app:from_settings
```

`render.yaml` puts that page on [Render](https://render.com)'s free plan: New > Blueprint, pick the
repository and type in the keys it asks for. There, `MAX_RUNS_PER_HOUR` caps what visitors can spend
of your quota. The free plan sleeps after 15 minutes and loses its disk, so paused runs go too.

`python -m evals.ask_or_skip` measures how well your model decides when to ask, on 36
labelled requests. 12 of them share no words with the examples in the prompt.

## Samples

Real runs of 13 December 2026, each as the brief and as JSON with every ad that was counted:

- "Data Analyst, Bangalore" is clear, so nothing is asked:
  [brief](samples/data-analyst-bangalore-india.md), [JSON](samples/data-analyst-bangalore-india.json)
- "Engineer, Texas" is vague. The agent asks two questions, answered with "Software" and "Austin":
  [brief](samples/software-engineer-austin-united-states.md),
  [JSON](samples/software-engineer-austin-united-states.json)

`talent-scout --audit` passes on both.

## Where things are

| | |
|---|---|
| `graph.py` | nodes, edges and the three routing decisions |
| `state.py` | every field the nodes share |
| `nodes/` | one file per step |
| `analysis/` | pay, skills, reposts, confidence, outlook, number check |
| `tools/` | the Adzuna client and the `search_jobs` tool |
| `audit.py` | the recount, written separately from `analysis/` |

Design decisions are in [docs/WRITEUP.md](docs/WRITEUP.md).

## Known limitations

- Job ads show demand, not supply. The outlook says how much competition there is for
  candidates, not how many candidates exist.
- Adzuna cuts ad texts at 500 characters, often before the requirements. Skill shares cover
  only the ads that name a skill, which can be few, and their confidence is lowered.
- Few ads state pay in some countries. In the Bangalore sample it is 5 of 66, so that band is
  a hint.
- A salary that only appears in an ad's text is missed. The text is used to find the period of a
  salary Adzuna gives, not to find new ones.
- The model is told to skip names that only describe the employer, such as "AWS" in an ad from
  Amazon Web Services. It does not always do so, and its reading varies a little between runs.
- An employer that posts under two names, such as Amazon and one of its teams, counts as two.
- An ad is on topic if its title has every word of the searched title. "Registered Nurse"
  therefore also counts "Registered Veterinary Nurse", which was 9 of 50 ads in one run.
- Pay without a stated period is judged by its size. The limits are per currency and can be
  wrong for unusual jobs, most of all in India, where high monthly and low yearly pay overlap.
- How many pages the other titles get is the model's choice, so pay and skills over all ads
  lean towards the titles it fetched more of. The figures per title do not.
- The outlook changes at fixed limits, so a market close to one can go either way.
- Remote jobs are found by the word "remote", and hybrid or on-site cannot be filtered.
- The number check catches invented figures, not a wrong conclusion drawn from right ones.
- Free model plans have low limits per minute. If the model cannot read a batch of ads,
  plain rules read them and the brief says how many.
- Exchange rates are fixed, with their date in the run notes.
- Adzuna's free plan is meant for evaluation and research. Commercial use needs a licence.
