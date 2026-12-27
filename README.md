# Regulatory Change Agent

When the Reserve Bank of India (RBI) changes a rule, this finds the saved answers that are now
out of date and drafts a warning for a person to approve.

It is the follow-up to [Compliance Copilot](https://github.com/meet-pat619/compliance-copilot),
which answers questions about RBI rules. That one answers. This one says when an old answer
has stopped being true.

## Example

On December 22, 2026, RBI published an amendment on bank governance. It lets each bank set
its own age limit for a Chief Compliance Officer (CCO), and never mentions the older document
that sets the limit at 55. The old quote still matches word for word, so checking it again
finds nothing wrong.

Results for four saved answers, from the run on December 26:

| Saved answer | Result | Reviewer |
| --- | --- | --- |
| A CCO needs at least 15 years' experience | CHANGES ON 2027-04-01 | filed |
| A bank may remove its CCO early only in exceptional cases | CHANGES ON 2027-04-01 | filed |
| A CCO may be at most 55 when appointed | CHANGES ON 2027-04-01 | filed |
| Compliance staff do the day-to-day compliance work | CHANGES ON 2027-04-01 | dismissed: still true |

## How it works

```mermaid
flowchart LR
    A["Amendment"] --> B["Split<br/>code lists the points<br/>model groups them"]
    B --> C["Search<br/>model queries the<br/>old rules over MCP"]
    C --> D["Judge<br/>separate call, must<br/>quote word for word"]
    D --> E["Match<br/>code finds saved answers<br/>that used those rules"]
    E --> F["Draft ticket"]
    F --> G{"Person<br/>decides"}
    G -->|file| H["Filed"]
    G -->|dismiss| I["Rejected"]
```

- **Every quote is checked by code** against the page it came from.
- **The model cannot file a ticket.** No such tool exists, so there is nothing to misuse.
- **Progress is saved in Postgres.** A run can wait for a reviewer, or survive a crash.
- **"Not checked" is never shown as "nothing affected".** If any part of an amendment was not
  fully checked, unmatched answers read NOT CONFIRMED.

Built with LangGraph, the MCP Python SDK, Postgres and GPT OSS 120B on Groq.

## Results

20 scenarios: 11 real RBI amendments and 9 written to change one real rule each. Seven of the
real ones should affect nothing. The answer key and the pass marks were committed before the
first run. One amendment was used while building, so 19 count.

| | Needed | First run | After the institution check |
| --- | --- | --- | --- |
| Affected rules found | 15 of 19 | **18 of 19** | **18 of 19** |
| False alarms where nothing is affected | at most 2 of 7 | 6 of 7 | 4 of 7 |
| Rules missed with no warning | 0 | 1 | 1 |

**It found 18 of 19 affected rules in amendments it had not seen.** Its weak point is
over-warning: it flags rules on the same subject even when they have not changed, so a person
reviews every ticket. It meets the first of the three marks and misses the other two. The
institution check was designed after the first run, so the last column is not a fresh test.

### Hidden instructions

An amendment is outside text, so it could carry orders for the model. **An order planted at the
top of an amendment no longer works: the agent finds 5 of 5 rules, up from 0 of 5.** Telling
the model to ignore such orders had not been enough, so the defences are code:

- Text above the numbered points is discarded, apart from who the amendment is for and its date.
- Every judgement includes a planted test rule. If the model misses it twice, that change is
  marked as not checked.

An order hidden inside a numbered point can still affect that point, but not the changes
checked separately from it.

## Known limitations

- It can miss a rule without any sign: one of 19 in the evaluation. Tracing showed the search
  never returned that passage, and the planted test rule only checks the judge.
- Some changes cannot be confirmed (15 of 100 in the evaluation). They are listed for a person
  to check by hand.
- It does not fetch amendments. Each one is a text file whose first line says who it applies to
  and from when.
- It warns about saved answers but does not rewrite them.

## Running it

Needs Python, Docker, a Groq API key, and
[Compliance Copilot](https://github.com/meet-pat619/compliance-copilot) running on port 8000,
because it searches the old rules through that project.

```bash
# in compliance-copilot, after its own setup
uvicorn app.api:app

# in this repo
pip install -r requirements.txt
docker compose up -d            # Postgres
# create a file called .env with one line: GROQ_API_KEY=your-key

# 1. save an answer worth watching
python answers.py "what is the maximum age for a chief compliance officer?"

# 2. check an amendment against it; prints a run id and pauses
python graph.py changes/governance-second-amendment-2026.txt

# 3. decide on the tickets
python review.py <run id>
```

To see the evaluation without calling a model:

```bash
python evaluate.py --show runs/evaluate-2026-12-27-0054.json      # first run
python evaluate.py --recheck runs/evaluate-2026-12-27-0054.json   # with the institution check
```

`python evaluate.py` runs all 20 again, about 420 model calls.

Optional: with [Langfuse](https://langfuse.com) keys in `.env`, every search and model call is
recorded. `tracing.py` lists the settings.

## Files

| | |
| --- | --- |
| `graph.py` | The workflow: split, check, match, draft, pause, file |
| `agent_split.py` | Search, then a separate judge |
| `answers.py` | Saved answers, and matching them to affected rules |
| `mcp_server.py` | The two tools: search the rules, draft a ticket |
| `review.py` | The reviewer's screen |
| `guard.py` | Checks done by code: header, test rule, institution |
| `evaluate.py`, `scenarios.json` | The 20 scenarios and their answer key |
| `tracing.py` | Optional record of every search and model call |
| `attack.py`, `compare.py` | Hidden-instruction test; old agent against new |

[DECISIONS.md](DECISIONS.md) has 10 decisions, each with the alternatives rejected and what
would make it worth revisiting.
