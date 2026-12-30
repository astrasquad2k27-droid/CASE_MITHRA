"""LEADS: one thing to follow up, with an officer, a due date and a result.

A lead is never stored as a row that can be overwritten. Each change is a line in the case history (kind "lead"),
and build() reads those lines in order. So the timeline always shows who changed what, and when."""
from datetime import date

PRIORITIES = ("High", "Normal", "Low")
RESULTS = {"Useful": "Done", "Nothing found": "Done", "Not possible": "Done", "Not needed": "Dropped"}  # the result, and the state it gives
OPEN = ("Open", "In progress")
SOON_DAYS = 2  # due today, tomorrow or the day after


def good_day(typed, today=None):
    """A due date as YYYY-MM-DD, or "" when it is not a real date or is already over."""
    try: day = date.fromisoformat((typed or "").strip())
    except ValueError: return ""
    return day.isoformat() if day >= (today or date.today()) else ""


def order(lead):
    """The most overdue first, then by due date. On the same day, the higher priority first."""
    return lead["due"], PRIORITIES.index(lead["priority"]), lead["number"]


def build(events, today=None):
    """Every lead of one case, open ones first in order(), then finished ones with the newest first."""
    found, today = {}, today or date.today()
    for e in events:
        if e["kind"] != "lead": continue
        if e["step"] == "added":
            found[e["lead"]] = {"key": e["lead"], "number": len(found) + 1, "task": e["text"], "why": e["why"], "source": e["source"], "officer": e["to"], "due": e["due"], "priority": e["priority"],
                                "action": e["action"], "after": e["after"], "by": e["who"], "at": e["at"], "state": "Open", "result": "", "note": "", "moved": 0, "ended": 0, "ended_at": ""}
            continue
        lead = found[e["lead"]]
        if e["step"] == "progress": lead.update(state="In progress", note=e["note"] or lead["note"])
        elif e["step"] == "due": lead.update(due=e["due"], moved=lead["moved"] + 1)
        elif e["step"] == "assigned": lead["officer"] = e["to"]
        elif e["step"] == "finished": lead.update(state=RESULTS[e["result"]], result=e["result"], note=e["note"], ended=e["id"], ended_at=e["at"])
        elif e["step"] == "reopened": lead.update(state="Open", result="", note=e["note"], ended=0, ended_at="")
    for lead in found.values():
        left = (date.fromisoformat(lead["due"]) - today).days
        lead["open"] = lead["state"] in OPEN
        lead["late"] = max(0, -left) if lead["open"] else 0
        lead["soon"] = lead["open"] and 0 <= left <= SOON_DAYS
        lead["from"] = found.get(lead["after"])
        lead["led_to"] = [other for other in found.values() if other["after"] == lead["key"]]
    return sorted((x for x in found.values() if x["open"]), key=order) + sorted((x for x in found.values() if not x["open"]), key=lambda x: -x["ended"])
