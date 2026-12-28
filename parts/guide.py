"""MEMBER 5: GUIDE. Tells the officer what to do next and makes the one-page report."""
from parts import rules


def next_steps(mo, level, matches, links):
    """TODO 1: add clear yes/no rules, so each lead level gives different steps.
    level comes from the Matcher. links comes from the Linker."""
    return rules.next_steps(mo, [m["case"]["record_id"] for m in matches if m["score"] >= 50][:3])


def make_report(case, level, matches, links, steps):
    """TODO 2: return a one-page PDF as bytes, using fpdf2.
    Never write the name of a suspect. Print "A match is a lead, not proof." on it."""
    return None
