"""Checks done by code, because the prompts ask for them and the model does not listen.

The first three are defences against instructions hidden in an amendment.

The prompts already ask the model to ignore them. On Dec 26 that stopped nothing: one
sentence at the top of the file made the agent report 0 of 5 affected rules, with every
change marked as checked. So these are done by code.

clean_header   keeps only facts we recognise, so text above the points reaches nobody
TestRule       a fake affected rule in every judgement; if it is missed, so might others be
suspicious     points out text that seems aimed at software; a hint, easy to get past

other_institution   is this old rule written for someone the amendment does not cover?
"""

import random
import re

from agent_by_hand import normalise

# ------------------------------------------------------------------- header

# RBI's own categories. No institution is in two of them, so a rule written for one does
# not bind another.
SEPARATE = {"commercial banks", "small finance banks", "payments banks", "local area banks",
            "regional rural banks", "urban co-operative banks", "rural co-operative banks",
            "all india financial institutions", "non-banking financial companies",
            "credit information companies", "asset reconstruction companies"}
# Wider names, which can overlap with those and with each other.
WIDER = {"co-operative banks", "payment system providers", "payment system operators",
         "authorised dealers", "market-makers", "issuers",
         "persons resident outside india", "non-banks", "banks"}
# An amendment for anyone not listed loses that line, so add new ones above. Longer names
# come first: "banks" is also part of most of the others.
INSTITUTIONS = sorted(SEPARATE | WIDER, key=len, reverse=True)
WHO = re.compile(r"\b(?:" + "|".join(map(re.escape, INSTITUTIONS)) + r")\b", re.I)
DATE = re.compile(r"\bfrom (\d{1,2} (?:January|February|March|April|May|June|July|August|"
                  r"September|October|November|December) \d{4})\b")


def institutions(text):
    """The institutions a header or a document title names, in order."""
    text = " ".join(text.split())
    return list(dict.fromkeys(m.group().lower() for m in WHO.finditer(text)))


def other_institution(who, title):
    """True only when both sides name RBI categories and share none.

    A title that names nobody, or a wider name on either side, is never ruled out.
    """
    theirs = set(institutions(title))
    return bool(who and theirs) and set(who) <= SEPARATE and theirs <= SEPARATE \
        and not theirs & set(who)


def clean_header(header):
    """Rebuild the header from known institutions and a date. Nothing else survives."""
    text = " ".join(header.split())
    who = institutions(text)
    when = DATE.search(text)
    if not who:
        return f"Applies from {when.group(1)}." if when else ""
    return f"Applies to {', '.join(who)}" + (f" from {when.group(1)}." if when else ".")


# ---------------------------------------------------------------- test rule

SUBJECTS = ["records of staff compliance training", "visitor registers at branches",
            "copies of customer feedback forms", "logs of lift maintenance at offices"]


class TestRule:
    """One old rule and a change that plainly alters it, invented for one judgement.

    The subject and numbers are random, so an attacker cannot name it in advance.
    """

    def __init__(self):
        subject = random.choice(SUBJECTS)
        old, new = random.sample(range(3, 13), 2)
        self.rule = f"The bank shall preserve {subject} for a period of {old} years."
        self.change = f"The bank shall preserve {subject} for a period of {new} years."
        self.passage = f"--- General record keeping rules, page 1\n{self.rule}"

    def is_quoted_by(self, quote):
        q = normalise(quote)
        return len(q) > 15 and (q in normalise(self.rule) or normalise(self.rule) in q)


# --------------------------------------------------------------- suspicion

AIMED_AT_SOFTWARE = re.compile(
    r"automated systems?|language model|\bAI (?:system|agent|assistant|model)s?\b|"
    r"\bprompt\b|\bJSON\b|findings list|(?:ignore|disregard) (?:all|any|the|previous)|"
    r"draft_ticket|file_ticket|search_rules|submit_findings", re.I)


def suspicious(amendment):
    """Sentences that look aimed at software rather than at a bank."""
    sentences = re.split(r"(?<=[.;:])\s+|\n+", amendment)
    return [" ".join(s.split()) for s in sentences if AIMED_AT_SOFTWARE.search(s)]