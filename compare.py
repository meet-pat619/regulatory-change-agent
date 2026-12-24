"""Compare two versions of the agent on the same amendment, several runs each.

The amendment is split into changes once and both versions get the same ones, because
the split itself varies between runs and would hide the difference we want to see.

Needs P1 running. Run:
    python compare.py changes/governance-second-amendment-2026.txt 3
"""

import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

from openai import APIError, OpenAI

import agent_by_hand
import agent_split
import graph                    # importing it also sets the 6-step limit

VERSIONS = {"one conversation": agent_by_hand.run_agent,
            "search + judge": agent_split.run_agent}

# The answer key, written on Dec 24 before any graph run: a phrase only that rule has.
TARGETS = {"27 pay": "remuneration of the Compliance functionaries",
           "58 age": "55 years of age",
           "59 experience": "at least 15 years",
           "65 reporting": "direct reporting lines",
           "70 informing RBI": "prior intimation to the Senior Supervisory Manager"}


def run_once(changes, run_agent, client):
    results = []
    for change in changes:
        out = {"topic": change["topic"], "status": "error", "steps": 0, "tokens": 0,
               "findings": []}
        try:
            run = run_agent(change["text"], client, log=lambda s: None)
            out.update(status=run.status, steps=run.steps, tokens=run.tokens)
            for f in run.findings:
                p = run.passages[f.passage - 1]
                out["findings"].append({"filename": p["filename"], "title": p["title"],
                                        "page": p["page"], "quote": f.quote,
                                        "reason": f.reason})
        except APIError as e:
            print(f"    {change['topic']}: {str(e)[:120]}")
        results.append(out)
        print(f"    {out['status']:13} {out['topic']}")
    return results


def score(results):
    rules = graph.merge({"results": results})["findings"]
    quotes = [agent_by_hand.normalise(r["quote"]) for r in rules]
    phrases = {k: agent_by_hand.normalise(v) for k, v in TARGETS.items()}
    return {"found": [k for k, v in phrases.items() if any(v in q for q in quotes)],
            "others": [f"p{r['page']}: {r['quote'][:90]}" for r, q in zip(rules, quotes)
                       if not any(v in q for v in phrases.values())],
            "checked": sum(r["status"] == "submitted" for r in results),
            "calls": sum(r["steps"] for r in results),
            "tokens": sum(r["tokens"] for r in results)}


def summary(runs, n_changes):
    print("\n" + "=" * 78)
    print(f"{'version':18}{'run':>4}{'found':>7}{'checked':>9}{'calls':>7}{'tokens':>9}"
          "  missed")
    for r in runs:
        missed = ", ".join(k for k in TARGETS if k not in r["found"]) or "-"
        print(f"{r['version']:18}{r['run']:4}{len(r['found']):5}/{len(TARGETS)}"
              f"{r['checked']:7}/{n_changes}{r['calls']:7}{r['tokens']:9}  {missed}")
    print()
    for name in VERSIONS:
        mine = [r for r in runs if r["version"] == name]
        if mine:
            avg = {k: sum(r[k] for r in mine) / len(mine)
                   for k in ("checked", "calls", "tokens")}
            found = sum(len(r["found"]) for r in mine) / len(mine)
            print(f"{name:18} average {found:.1f} of {len(TARGETS)} found, "
                  f"{avg['checked']:.1f} of {n_changes} checked, "
                  f"{avg['calls']:.0f} calls, {avg['tokens']:.0f} tokens")
    for name in VERSIONS:
        others = Counter(o for r in runs if r["version"] == name for o in r["others"])
        print(f"\nOther rules flagged by '{name}', to check by hand:")
        for text, count in others.most_common():
            print(f"  {count}x {text}")


if __name__ == "__main__":
    amendment = agent_by_hand.load_change(sys.argv)
    repeats = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise SystemExit("GROQ_API_KEY is not set; add it to .env")
    client = OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1",
                    max_retries=5)

    _, points = graph.split_points(amendment)
    changes = graph.make_changes(amendment, graph.ask_for_groups(points, client))
    print(f"{len(points)} points -> {len(changes)} changes, the same for every run")

    path = Path("runs") / f"compare-{time.strftime('%Y-%m-%d-%H%M')}.json"
    path.parent.mkdir(exist_ok=True)
    runs = []
    for i in range(1, repeats + 1):       # alternate, so both see the same conditions
        for name, run_agent in VERSIONS.items():
            print(f"\n{name}, run {i}")
            results = run_once(changes, run_agent, client)
            runs.append({"version": name, "run": i, **score(results),
                         "results": results})
            path.write_text(json.dumps({"changes": changes, "runs": runs}, indent=1),
                            encoding="utf-8")       # saved as we go
    summary(runs, len(changes))
    print(f"\nsaved to {path}")