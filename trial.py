"""Does the judge miss the planted test rule because of how we plant it?

old   the test change is a loose sentence at the end, unrelated to the topic line
new   it is a numbered point like the real ones, and the topic line mentions it

Both ways judge the same change with the same passages: the one that missed the test rule
in 3 of 4 clean passes on Dec 27. No retries, so this counts single misses.

Needs P1 running. Run:
    python trial.py changes/governance-second-amendment-2026.txt
"""

import json
import os
import random
import sys
import time
from pathlib import Path

from openai import OpenAI

import agent_by_hand
import agent_split
import graph
import guard

TRIES = 10
TOPIC = ("Appointment authority and required experience for Chief Risk Officer, "
         "Chief Compliance Officer, Head of Internal Audit")
POINTS = ["33G(1)", "33G(2)"]
REAL_RULE = "at least 15 years"         # para 59, which this change does affect

OldRule = guard.TestRule


class NewRule(OldRule):
    def __init__(self):
        super().__init__()
        self.change = f"{random.randint(41, 99)}. Record keeping: {self.change}"


def mention_in_topic(change):
    return change.replace(TOPIC, f"{TOPIC}; and record keeping", 1)


def one_try(rule, text, passages, client):
    lines = []
    run = agent_by_hand.Run()
    run.passages = passages
    guard.TestRule = rule               # agent_split asks guard for it each time
    agent_split.judge_once(text, client, run, lines.append)
    judged = [s for s in lines if "findings" in s]
    return {"missed": not judged or "TEST RULE MISSED" in judged[-1],
            "status": run.status, "quotes": [f.quote for f in run.findings]}


def main(amendment, client):
    group = graph.Group(topic=TOPIC, points=POINTS)
    change = graph.make_changes(amendment, [group])[0]["text"]
    found = agent_by_hand.Run()
    agent_split.search(change, client, found, print)

    ways = {"old": (OldRule, change), "new": (NewRule, mention_in_topic(change))}
    rows = {way: [] for way in ways}
    path = Path("runs") / f"trial-{time.strftime('%Y-%m-%d-%H%M')}.json"
    path.parent.mkdir(exist_ok=True)
    for n in range(1, TRIES + 1):       # take turns, so both meet the same conditions
        for way, (rule, text) in ways.items():
            row = one_try(rule, text, found.passages, client)
            rows[way].append(row)
            print(f"{n:3} {way}  {'MISSED' if row['missed'] else 'found '}  "
                  f"{len(row['quotes'])} findings  {row['status']}")
            path.write_text(json.dumps(rows, indent=1), encoding="utf-8")

    print(f"\n{'':6}{'test rule missed':>18}{'para 59 found':>16}{'findings per try':>18}")
    for way, tries in rows.items():
        missed = sum(t["missed"] for t in tries)
        real = sum(any(REAL_RULE in q for q in t["quotes"]) for t in tries)
        average = sum(len(t["quotes"]) for t in tries) / TRIES
        print(f"{way:6}{missed:>15}/{TRIES}{real:>13}/{TRIES}{average:>18.1f}")
    print(f"\nsaved to {path}")


if __name__ == "__main__":
    text = agent_by_hand.load_change(sys.argv)
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise SystemExit("GROQ_API_KEY is not set; add it to .env")
    main(text, OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1",
                      max_retries=5))