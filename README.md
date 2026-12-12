# Talent Market Scout

A LangGraph agent that turns a hiring request such as "Data Analyst, Bangalore" into a
short market brief: how many jobs are open, what they pay, which skills employers ask
for and how hard the role will be to fill.

Work in progress.

## Setup

Requires Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[anthropic,dev]"
cp .env.example .env               # then add your keys
pytest
```

## Run

```bash
talent-scout "Data Analyst, Bangalore"
talent-scout "Engineer, Texas"                               # asks before it searches
talent-scout "Engineer, Texas" --answers "Software" "Austin"
talent-scout "Data Analyst, Bangalore" --review              # shows the plan for you to edit
talent-scout "Data Analyst, Bangalore" --currency USD        # remembered, until --currency local
talent-scout "Data Analyst, Bangalore" --out runs            # saves the brief as JSON and Markdown
talent-scout --audit runs/data-analyst-bangalore-india.json  # recounts its figures from the ads
```

Or in the browser, with both pauses and live progress:

```bash
pip install -e ".[ui]"
uvicorn --factory talent_scout.ui.app:from_settings
```

Press Ctrl+C at a question to leave the run paused. It prints the command to resume it.
Paused runs and preferences are kept in `.talent-scout/` in the current folder.

Without Adzuna keys it runs on made-up postings and says so.
