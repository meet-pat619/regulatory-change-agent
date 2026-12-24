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