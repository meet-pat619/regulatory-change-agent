"""Run the agent on the 20 scenarios and score it against scenarios.json.

The answer key was written and committed before any run. Scenario 1 is the amendment the
agent was tuned on, so it is reported but does not count towards the pass marks.

A rule counts as found when the agent quotes its numbered paragraph. A missed rule is
"silent" when every change in that scenario was marked as checked: P2 would then tell the
user NO IMPACT FOUND instead of NOT CONFIRMED.

Needs P1 running. Run:
    python evaluate.py                       all 20
    python evaluate.py 12 13                 only these scenarios
    python evaluate.py --resume <file>       finish a run that stopped or had errors
    python evaluate.py --show <file>         print the scores again, no model calls
    python evaluate.py --recheck <file>      the same, after applying today's institution
                                             check to flags saved before it existed
    python evaluate.py --sort <file>         recheck, then sort the saved flags into
                                             changed and related: one call per change,
                                             no searching, and P1 is not needed
"""

import json
import os
import sys
import time
from pathlib import Path

from openai import OpenAI

import graph
import guard
import sorter
from agent_by_hand import normalise

SCENARIOS = json.loads(Path("scenarios.json").read_text(encoding="utf-8"))
TUNED_ON = 1

# Set on Dec 27, before the first run.
MIN_FOUND = 15          # of 19 must-find rules
MAX_FALSE_ALARMS = 2    # of 7 scenarios where nothing is affected
MAX_SILENT = 0          # missed rules with no sign that anything went unchecked


# ----------------------------------------------------------------- running

def run_scenario(scenario, client):
    text = Path("changes", f"{scenario['change']}.txt").read_text(encoding="utf-8")
    _, points = graph.split_points(text)
    changes = graph.make_changes(text, graph.ask_for_groups(points, client))
    results = []
    for change in changes:
        lines = []
        results.append({**graph.check_change(change, client, lines.append), "log": lines})
        r = results[-1]
        print(f"    {r['status']:17}{len(r['findings']):2} findings  {r['topic'][:60]}")
    return results


def recheck(done):
    """Set aside rules for other institutions in results saved without that check."""
    for s in SCENARIOS:
        text = Path("changes", f"{s['change']}.txt").read_text(encoding="utf-8")
        who = guard.institutions(graph.split_points(text)[0])
        for r in done.get(str(s["id"]), []):
            r["findings"] = [f for f in r["findings"]
                             if not guard.other_institution(who, f["title"])]
    return done


def sort_saved(done, client, path):
    """Run only the sorting step on saved flags, so nothing else can differ."""
    for s in SCENARIOS:
        text = Path("changes", f"{s['change']}.txt").read_text(encoding="utf-8")
        print(f"\n{s['id']}. {s['change']}")
        for r in done.get(str(s["id"]), []):
            if not r["findings"]:
                continue
            group = graph.Group(topic=r["topic"], points=r["points"])
            change = graph.make_changes(text, [group])[0]
            r["findings"], r["related"], tokens = sorter.sort_flags(
                change["text"], r["findings"], client, lambda line: print("   ", line))
            r["steps"] += 1
            r["tokens"] += tokens
        path.write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
    return done


# ----------------------------------------------------------------- scoring

def matches(finding, rule):
    """Is this finding from the paragraph the key names?"""
    if finding["filename"] != rule["file"]:
        return False
    quote = normalise(finding["quote"])
    # Without a paragraph number, "paragraph" may be a whole passage, so only the quote
    # itself can be trusted.
    paragraph = normalise(finding["paragraph"]) if finding["number"] else ""
    return any(normalise(p) in quote or normalise(p) in paragraph for p in rule["any_of"])


def score(scenario, results):
    findings = [f for r in results for f in r["findings"]]
    expected = scenario["must"] + scenario["fine"]
    extra = {}                                       # one entry per rule, not per quote
    for f in findings:
        if not any(matches(f, rule) for rule in expected):
            extra.setdefault((f["filename"], f["number"] or f["quote"]), f)
    unchecked = [r for r in results if r["status"] != "submitted"]
    related = [f for r in results for f in r.get("related", [])]
    missed = []
    for m in scenario["must"]:
        if not any(matches(f, m) for f in findings):
            missed.append({**m, "sorted_away": any(matches(f, m) for f in related)})
    return {"found": len(scenario["must"]) - len(missed), "missed": missed,
            "extra": list(extra.values()), "changes": len(results),
            "related": len({(f["filename"], f["number"] or f["quote"]) for f in related}),
            "unchecked": len(unchecked),
            "silent": 0 if unchecked else len(missed),
            "calls": sum(r["steps"] for r in results),
            "tokens": sum(r["tokens"] for r in results)}


def report(done):
    rows = [(s, score(s, done[str(s["id"])])) for s in SCENARIOS if str(s["id"]) in done]
    print("\n" + "=" * 92)
    print(f"{'':3}{'scenario':34}{'kind':16}{'found':>7}{'extra':>7}{'unchecked':>11}"
          f"{'silent':>8}{'calls':>6}")
    for s, r in rows:
        found = f"{r['found']}/{len(s['must'])}" if s["must"] else "-"
        unchecked = f"{r['unchecked']}/{r['changes']}"
        print(f"{s['id']:2} {s['change'][:33]:34}{s['kind']:16}{found:>7}"
              f"{len(r['extra']):>7}{unchecked:>11}{r['silent']:>8}{r['calls']:>6}")

    for title, key in (("MISSED", "missed"), ("EXTRA FLAGS", "extra")):
        print(f"\n{title}")
        for s, r in rows:
            for x in r[key]:
                if key == "missed":
                    print(f"  {s['id']:2}  {x['file']}, {x['rule']}"
                          + ("  SILENT" if r["silent"] else "")
                          + ("  sorted as related" if x["sorted_away"] else ""))
                else:
                    print(f"  {s['id']:2}  {x['filename']}, para {x['number'] or '?'}, "
                          f"page {x['page']}: {x['quote'][:70]}")

    counted = [(s, r) for s, r in rows if s["id"] != TUNED_ON]
    nothing = [(s, r) for s, r in counted if not s["must"]]
    total = sum(len(s["must"]) for s, _ in counted)
    found = sum(r["found"] for _, r in counted)
    alarms = sum(bool(r["extra"]) for _, r in nothing)
    silent = sum(r["silent"] for _, r in counted)
    print(f"\n{len(counted)} scenarios counted (not {TUNED_ON}, which was tuned on): "
          f"{sum(len(r['extra']) for _, r in counted)} extra flags, "
          f"{sum(r['related'] for _, r in counted)} rules sorted as related")
    if len(rows) < len(SCENARIOS):
        print("Not all scenarios have run, so the pass marks do not apply yet.")
    print(f"  must-find rules found    {found}/{total}   needs at least {MIN_FOUND}"
          f"   {'PASS' if found >= MIN_FOUND else 'FAIL'}")
    for kind in ("real", "constructed"):
        part = [(s, r) for s, r in counted if s["kind"] == kind and s["must"]]
        print(f"      {kind:21}{sum(r['found'] for _, r in part)}/"
              f"{sum(len(s['must']) for s, _ in part)}")
    print(f"  false alarms             {alarms}/{len(nothing)}   at most "
          f"{MAX_FALSE_ALARMS}   {'PASS' if alarms <= MAX_FALSE_ALARMS else 'FAIL'}")
    print(f"  missed silently          {silent}   at most {MAX_SILENT}"
          f"   {'PASS' if silent <= MAX_SILENT else 'FAIL'}")
    print(f"  {sum(r['calls'] for _, r in rows)} agent calls, "
          f"{sum(r['tokens'] for _, r in rows)} tokens")


# -------------------------------------------------------------------- main

def main(client, path, only=()):
    done = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    for s in SCENARIOS:
        before = done.get(str(s["id"]))
        if only and s["id"] not in only:
            continue
        if before and not any(r["status"] == "error" for r in before):
            continue
        print(f"\n{s['id']}. {s['change']}")
        done[str(s["id"])] = run_scenario(s, client)
        # Saved after every scenario, so a crash loses at most one.
        path.write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
    report(done)
    print(f"\nsaved to {path}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] in (["--show"], ["--recheck"]):
        saved = json.loads(Path(args[1]).read_text(encoding="utf-8"))
        report(recheck(saved) if args[0] == "--recheck" else saved)
        raise SystemExit
    if args[:1] == ["--sort"] and not Path(args[1]).is_file():
        raise SystemExit(f"No such file: {args[1]}")
    resume = Path(args[1]) if args[:1] == ["--resume"] else None
    if resume and not resume.is_file():
        raise SystemExit(f"No such file: {resume}")
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise SystemExit("GROQ_API_KEY is not set; add it to .env")
    Path("runs").mkdir(exist_ok=True)
    groq = OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1", max_retries=5)
    if args[:1] == ["--sort"]:
        saved = json.loads(Path(args[1]).read_text(encoding="utf-8"))
        target = Path("runs", f"sorted-{time.strftime('%Y-%m-%d-%H%M')}.json")
        report(sort_saved(recheck(saved), groq, target))
        print(f"\nsaved to {target}")
        raise SystemExit
    main(groq, resume or Path("runs", f"evaluate-{time.strftime('%Y-%m-%d-%H%M')}.json"),
         [] if resume else [int(a) for a in args])
