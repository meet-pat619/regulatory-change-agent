"""Saved P1 answers, and which of them an amendment puts at risk.

P1 forgets an answer once it is given. This keeps each one with the exact quote it
relied on, so that when a rule changes we can say which old answers used that rule.
No model is involved: matching is done on numbered paragraphs, by code.

Save answers (P1 must be running):  python answers.py "first question" "second question"
List them:                          python answers.py
Check them against an amendment:    python graph.py changes/<file>.txt
"""

import os
import re
import sqlite3
import sys
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

import requests
from dotenv import load_dotenv

from agent_by_hand import normalise

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
P1_URL = os.environ.get("P1_URL", "http://127.0.0.1:8000")
DB = Path(os.environ.get("ANSWERS_DB", ROOT / "answers.db"))
K = 5                                     # must be the same for /ask and /search


# ----------------------------------------------------------- which paragraph

PARAGRAPH = re.compile(r"^(\d+[A-Z]*)\.\s", re.M)


def paragraph_of(quote, text):
    """The numbered paragraph of `text` holding this quote: (number, its full text).

    The number is None when the passage starts in the middle of a paragraph.
    """
    starts = list(PARAGRAPH.finditer(text))
    cuts = [0] + [m.start() for m in starts] + [len(text)]
    numbers = [None] + [m.group(1) for m in starts]
    for number, a, b in zip(numbers, cuts, cuts[1:]):
        if normalise(quote) in normalise(text[a:b]):
            return number, text[a:b].strip()
    return None, quote                    # the quote runs across two paragraphs


def same_rule(a, b):
    """Do two quoted rules come from the same numbered paragraph?"""
    if a["filename"] != b["filename"]:
        return False
    if a["number"] and a["number"] == b["number"] and abs(a["page"] - b["page"]) <= 1:
        return True                       # page check: some documents restart numbering
    qa, qb = normalise(a["quote"]), normalise(b["quote"])
    return qa in normalise(b["paragraph"]) or qb in normalise(a["paragraph"])


# ------------------------------------------------------------------- storage

def database():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("""CREATE TABLE IF NOT EXISTS answers (
                      id INTEGER PRIMARY KEY,
                      question TEXT NOT NULL UNIQUE,
                      answer TEXT NOT NULL,
                      saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("""CREATE TABLE IF NOT EXISTS citations (
                      answer_id INTEGER NOT NULL
                          REFERENCES answers(id) ON DELETE CASCADE,
                      filename TEXT NOT NULL,
                      title TEXT NOT NULL,
                      page INTEGER NOT NULL,
                      number TEXT,
                      paragraph TEXT NOT NULL,
                      quote TEXT NOT NULL)""")
    return db


def ask_p1(path, question):
    r = requests.post(f"{P1_URL}{path}", json={"question": question, "k": K}, timeout=120)
    r.raise_for_status()
    return r.json()


def save(question):
    """Ask P1 and keep the reply. Returns a line saying what happened."""
    reply = ask_p1("/ask", question)
    if not reply["answerable"]:
        return "not saved: P1 found no answer"
    if reply["unverified"] or not reply["citations"]:
        return "not saved: a quote could not be verified"

    # /ask returns the quote but not the passage around it. The same search returns
    # the same passages, which is where the paragraph comes from.
    passages = ask_p1("/search", question)["passages"]
    citations = []
    for c in reply["citations"]:
        text = next((p["text"] for p in passages if p["filename"] == c["filename"]
                     and normalise(c["quote"]) in normalise(p["text"])), c["quote"])
        number, paragraph = paragraph_of(c["quote"], text)
        citations.append((c["filename"], c["title"], c["page"], number, paragraph,
                          c["quote"]))

    with closing(database()) as db, db:
        db.execute("DELETE FROM answers WHERE question = ?", (question,))
        new_id = db.execute("INSERT INTO answers (question, answer) VALUES (?, ?)",
                            (question, reply["answer"])).lastrowid
        db.executemany("INSERT INTO citations VALUES (?, ?, ?, ?, ?, ?, ?)",
                       [(new_id, *c) for c in citations])
    return "saved, relying on " + ", ".join(
        f"{f} para {n or '?'}" for f, _, _, n, _, _ in citations)


def load():
    with closing(database()) as db:
        answers = [dict(a) for a in db.execute("SELECT * FROM answers ORDER BY id")]
        for a in answers:
            a["citations"] = [dict(c) for c in db.execute(
                "SELECT * FROM citations WHERE answer_id = ?", (a["id"],))]
    return answers


# --------------------------------------------------------------- the verdict

def effective_date(amendment):
    """The date in 'from 1 April 2027', or None if the text does not give one."""
    m = re.search(r"\bfrom (\d{1,2} [A-Z][a-z]+ \d{4})", amendment)
    try:
        return datetime.strptime(m.group(1), "%d %B %Y").date() if m else None
    except ValueError:
        return None


def check(answers, results, amendment, today=None):
    """Mark every saved answer, given what the agent found for each change."""
    today = today or date.today()
    starts = effective_date(amendment)
    findings = [f for r in results for f in r["findings"]]
    everything_checked = all(r["status"] == "submitted" for r in results)

    marked = []
    for a in answers:
        hits = [f for f in findings if any(same_rule(c, f) for c in a["citations"])]
        if hits and starts and starts > today:
            status = f"CHANGES ON {starts}"
        elif hits:
            status = "NEEDS REVIEW"
        elif everything_checked:          # not "safe": the agent can still miss a rule
            status = "NO IMPACT FOUND"
        else:                             # the unchecked part might be the one that hits
            status = "NOT CONFIRMED"
        marked.append({"question": a["question"], "answer": a["answer"],
                       "status": status, "rules": a["citations"],
                       "reasons": list(dict.fromkeys(f["reason"] for f in hits))})
    return marked


if __name__ == "__main__":
    for question in sys.argv[1:]:
        print(f"{question}\n  {save(question)}\n")
    if len(sys.argv) == 1:
        for a in load():
            rules = ", ".join(f"{c['title']}, para {c['number'] or '?'}"
                              for c in a["citations"])
            print(f"{a['id']}. {a['question']}\n   {a['answer']}\n   {rules}\n")