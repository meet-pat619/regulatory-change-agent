"""The person's side: decide which draft tickets to file, then let the run finish.

    python review.py                    list runs
    python review.py <run id>           decide on a run that is waiting
    python review.py <run id> --again   change earlier decisions on a finished run

The screen puts the old rule beside the amendment's own words, because a reviewer who
sees only the model's opinion tends to trust it. Every decision is kept with its reason.
Leaving early (Ctrl+C) decides nothing.
"""

import math
import re
import sys
import textwrap
from collections import Counter
from contextlib import closing

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command

import answers
import graph
import mcp_server

STATUS = {"approve": "filed", "reject": "rejected"}


# ----------------------------------------------- which part of the amendment

# A change can hold three numbered points, and a reason is usually about one of them.
# Word overlap finds it. This only decides what to show, never what to file.

COMMON = set("the a an of to and or in for by with is be shall that this which as on at "
             "from not it its any their such change rule existing bank banks cro cco "
             "hia".split())


def words(text):
    return {w[:6] for w in re.findall(r"[a-z]+", text.lower())
            if len(w) > 2 and w not in COMMON}


def points_behind(reason, labels, points):
    """The points a reason is about: the best match, and any other close to it."""
    own = {k: words(points[k].split("\n", 1)[-1]) for k in points}
    spread = Counter(w for ws in own.values() for w in ws)
    asked = words(reason)
    score = {k: sum(1 / spread[w] for w in asked & own[k]) / math.sqrt(len(own[k]) or 1)
             for k in labels}
    best = max(score.values())
    return [k for k in labels if score[k] >= best * 0.5]


def evidence(ticket, state):
    """What the reviewer compares: [(old rule, points of the amendment, reasons)]."""
    _, points = graph.split_points(state["amendment"])
    saved = next(a for a in state["answers"] if a["question"] == ticket["question"])
    rows = []
    for rule in saved["rules"]:
        shown, reasons = [], []
        for change, result in zip_by_points(state):
            for f in result["findings"]:
                if answers.same_rule(rule, f):
                    reasons.append(f["reason"])
                    shown += points_behind(f["reason"], change["points"], points)
        if reasons:
            rows.append((rule, [(k, points[k]) for k in points if k in shown], reasons))
    return rows


def zip_by_points(state):
    """Pair each change with its result. Results arrive in any order."""
    done = {tuple(r["points"]): r for r in state["results"]}
    return [(c, done[tuple(c["points"])]) for c in state["changes"]]


# ------------------------------------------------------------------ the screen

def show(label, text):
    body = " ".join(text.split())
    print(textwrap.fill(body, 88, initial_indent=f"{label:17}",
                        subsequent_indent=" " * 17))


def ask(ticket, state):
    starts = answers.effective_date(state["amendment"])
    when = f"on {starts:%B} {starts.day}, {starts.year}" if starts else "now"
    print("\n" + "=" * 88)
    show(f"TICKET {ticket['id']}", ticket["question"])
    print()
    show("SAVED ANSWER", ticket["answer"])
    for rule, points, reasons in evidence(ticket, state):
        print("\n" + "- " * 44)
        show("OLD RULE", f"\"{rule['quote']}\" (para {rule['number'] or '?'}, "
                         f"page {rule['page']})")
        print()
        for i, (label, text) in enumerate(points):
            show("AMENDMENT SAYS" if i == 0 else "", f"{label}: "
                 + text.split("\n", 1)[-1])
        print()
        for i, reason in enumerate(reasons):
            show("model's view" if i == 0 else "", f"* {reason}")
    print()
    show("DECIDE", f"The amendment takes effect {when}. Could someone who follows the "
                   "SAVED ANSWER go wrong after that? The model's view may be mistaken.")
    while True:
        reply = input("  [y] yes, file the ticket   [n] no, dismiss it   > ").strip().lower()
        if reply in ("y", "yes", "n", "no"):
            break
    note = ""
    while not note:
        note = input("  why, in one line > ").strip()
    return ("approve" if reply.startswith("y") else "reject"), note


# ------------------------------------------------------------------- decisions

def record(tickets, decisions):
    """Add to the decision log. Nothing in it is ever changed or removed."""
    with closing(mcp_server.database()) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS decisions (
                          ticket_id INTEGER NOT NULL REFERENCES tickets(id),
                          status TEXT NOT NULL,
                          note TEXT NOT NULL,
                          decided_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        db.executemany("INSERT INTO decisions (ticket_id, status, note) VALUES (?, ?, ?)",
                       [(t["id"], STATUS[d], note)
                        for t, (d, note) in zip(tickets, decisions)])


def change_status(tickets, decisions):
    with closing(mcp_server.database()) as db, db:
        db.executemany("UPDATE tickets SET status = ? WHERE id = ?",
                       [(STATUS[d], t["id"]) for t, (d, _) in zip(tickets, decisions)])


def list_runs(app, saver):
    rows = saver.conn.execute(
        "SELECT thread_id FROM checkpoints GROUP BY thread_id ORDER BY max(checkpoint_id)")
    for row in rows.fetchall():
        state = app.get_state(graph.run_config(row["thread_id"]))
        status = ("waiting for review" if "review" in state.next
                  else "unfinished" if state.next else "finished")
        print(f"{status:20}{row['thread_id']}")


def main(run_id=None, again=False):
    with PostgresSaver.from_conn_string(graph.DATABASE_URL) as saver:
        saver.setup()
        app = graph.build_graph(client=None, checkpointer=saver)   # no model needed now
        if run_id is None:
            return list_runs(app, saver)

        config = graph.run_config(run_id)
        run = app.get_state(config)
        tickets = run.values.get("tickets", [])
        waiting = "review" in run.next
        if not waiting and not (again and tickets and not run.next):
            raise SystemExit(f"Nothing is waiting for review under {run_id}")

        print(f"{len(tickets)} tickets for {run.values['name']}")
        decisions = [ask(t, run.values) for t in tickets]
        record(tickets, decisions)
        if waiting:
            app.invoke(Command(resume={str(t["id"]): d
                                       for t, (d, _) in zip(tickets, decisions)}),
                       config, durability="sync")
        else:
            change_status(tickets, decisions)

    print("\nDone:")
    for t in tickets:
        print(f"  ticket {t['id']}: {mcp_server.read_ticket(t['id']).status}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--again"]
    if len(args) > 1:
        raise SystemExit(__doc__)
    try:
        main(*args, again="--again" in sys.argv)
    except (KeyboardInterrupt, EOFError):
        raise SystemExit("\nStopped. Nothing was decided.")