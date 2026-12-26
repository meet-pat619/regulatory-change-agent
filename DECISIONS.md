# Decisions

Design decisions for this project, each with the alternatives that were rejected
and the trigger that would make it worth revisiting. Newest at the bottom.

## P2 tracks old answers, not a sample bank policy (Dec 23)

Alternatives: map each new circular to an invented internal policy.

An invented policy proves nothing about real documents. RBI's Governance Second
Amendment (Dec 22, 2026) changes who a Chief Compliance Officer reports to without
naming the Compliance Function Directions, so every old quote still matches while
the answer goes out of date. Checking quotes alone cannot catch that.

Revisit when: a real bank policy is available to test against.

## Fixed workflow with one agent step (Dec 23)

Alternatives: one agent for the whole job; several cooperating agents.

Only the clause search needs a model to choose its next action, because one amendment
holds several changes and the right queries are not known in advance. Every other step
is predictable, so it stays ordinary code that can be tested.

Revisit when: the 20-scenario evaluation shows another step failing for lack of choice.

## Finishing is a tool the code can refuse (Dec 24)

Alternatives: accept the model's final text as the answer.

The agent ends by calling `submit_findings`, which rejects any quote that is not
verbatim in a passage it was shown. Hitting the 12-step limit is a separate status, so
"ran out of steps" never reads as "nothing affected". This proves a quote is real, not
that the clause is affected.

Revisit when: the evaluation measures wrongly flagged clauses.

## Searching and judging are separate calls (Dec 24)

Alternatives: one conversation that searches and then submits its findings.

In one conversation the model kept calling the search tool after it was withdrawn, mixed
up paragraph and passage numbers, and lost good findings when one quote beside them was
bad. Now the agent only searches; a fresh call with no tools judges, and code matches each
quote to its passage. Three runs each on the same input: 5.0 of 5 target rules against
4.0. The cost is about five weak flags per run, up from two.

Replaces the `submit_findings` decision above, which only the older agent still uses.

Revisit when: the 20-scenario evaluation shows the weak flags outweigh the extra finds.

## Tickets are drafts only; no tool can file one (Dec 26)

Alternatives: a `file_ticket` tool with a prompt telling the model to ask first.

The MCP server offers `search_rules` and `draft_ticket`, and nothing that files. An
amendment is outside text that could carry instructions, and 16 of the agent's 39 extra
flags were weak or wrong, so a model that could file would file those too. Leaving the
ability out holds for any app that connects; a prompt does not.

Revisit when: never for the model. A person files, through the approval step.

## Saved answers are matched on the numbered paragraph (Dec 26)

Alternatives: match on document, page, or exact quote.

RBI amends numbered paragraphs, so that is the unit that changes. Page matching would flag
an answer citing para 30 because the pay rule, para 27, shares its page. Quote matching
misses when P1 and the agent quote different sentences of one paragraph. An answer that
is not hit is marked "no impact found", never "safe", because the agent can miss a rule.

First live run: 3 of 4 answers right. The false alarm came from a weak flag, not from the
matching.

Revisit when: a paragraph split across two chunks causes a missed match.

## Runs pause in Postgres for a person (Dec 26)

Alternatives: ask in the terminal while the program waits; file tickets automatically.

A reviewer may answer hours later, so each step is saved and the program can close.
Drafting, review and filing are separate steps, because a paused step reruns from its
first line. A person alone is not a safeguard: the first review got 2 of 4 tickets wrong
from a screen that showed the model's opinion. It now shows the amendment's own words.

Revisit when: more than one person reviews the same run.

## Injection defences are code, and the noisy alarm stays (Dec 27)

Alternatives: rely on the prompt; a test rule the judge finds more easily.

The prompt already said to ignore instructions, and one hidden sentence still took the
agent from 5 of 5 rules to 0. Code now rebuilds the header, and plants a fake affected
rule in each judgement; a judge that misses it twice leaves that change unchecked. This
leaves 8% of changes unchecked in normal runs. An easier test rule cut that to 3%, but a
real rule was then lost four times in changes marked as checked, so it was rejected.

Revisit when: the evaluation shows a way to cut false alarms with no silent losses.

## Scored on 20 scenarios with the key committed first (Dec 27)

Alternatives: keep testing on the one tuned amendment; run first and judge the flags after.

Eleven real RBI amendments and nine constructed ones, seven of which should affect
nothing. The key and three pass marks were in git before the first run, which found 18 of
19 rules but raised false alarms in 6 of those 7 and missed one rule with no warning. Two
of the three marks fail. They are published, not moved.

Revisit when: new amendments are added. These 20 have now been seen, so they cannot prove
a further gain.

## Code decides which institution a rule is for (Dec 27)

Alternatives: ask in the prompt; a second model call that sorts "changed" from "related".

The prompt already asked, and 28 commercial bank rules were still flagged for other
institutions. Comparing the amendment's first line with the document's title removed 29
wrong flags and no rule in the key: false alarms went from 6 to 4 of 7. The second call
reached 3 of 7 but lost two real rules, so it was rejected. A wrong flag costs a reviewer
a minute; a lost rule costs an answer nobody knows is wrong.

Revisit when: a document covers an institution its title does not name.
