"""WORKFLOW: where one case stands. It reads the case, its history and its evidence, and changes nothing.

brief()      stages, finished and pending work, the next step with its reason, and why a case needs attention
decisions()  what officers decided about possible connections
Everything comes from saved history lines, so each point can be traced to a person and a time."""
from datetime import date, datetime

from parts import explain, leads, messy, questions

STAGES = [("recorded", "Complaint recorded"), ("details", "Complainant's details"), ("evidence", "Evidence"), ("links", "Similar cases"), ("review", "Supervisor review"), ("closed", "Closed")]
DECISIONS = {"confirmed": "Confirmed by an officer", "rejected": "Rejected by an officer", "review": "Needs a closer look"}
CHECKED = ("Not reviewed", "Verified", "Needs more", "Rejected")
AS_QUESTION = {"last_seen": "last_seen", "number": "number", "serial": "marks", "who_knew": "who_knew"}  # these next checks are already questions
QUIET_DAYS, VIDEO_DAYS = 7, 30  # after a month a missing video is still work to do, but no longer an alarm


def decisions(case_id, history):
    """{other case: the newest decision}. A decision made in either case counts for both."""
    lines = [(e, e["other"]) for e in history.get(case_id, []) if e["kind"] == "link"]
    lines += [(e, other) for other, events in history.items() if other != case_id for e in events if e["kind"] == "link" and e["other"] == case_id]
    return {other: e for e, other in sorted(lines, key=lambda x: x[0]["id"])}


def _newest(events, kind, key=None):
    return next((e for e in reversed(events) if e["kind"] == kind and (key is None or e.get("key") == key)), None)


def days_since(day):
    try: return (date.today() - date.fromisoformat(day[:10])).days
    except (TypeError, ValueError): return None


def ago(at):
    """A short time that is easy to read: "5 min ago"."""
    minutes = int((datetime.now() - datetime.fromisoformat(at)).total_seconds() // 60)
    if minutes < 1: return "just now"
    if minutes < 60: return f"{minutes} min ago"
    if minutes < 1440: return f"{minutes // 60} h ago"
    days = minutes // 1440
    return "yesterday" if days == 1 else f"{days} days ago" if days < 30 else messy.nice_date(at[:10])


def brief(case, result, joined, history, evidence, open_numbers=0):
    """case is the saved case, result is what app.look() found, joined are its possible connections."""
    events, decided = history.get(case["record_id"], []), decisions(case["record_id"], history)
    asked, _ = questions.build(result["case"])
    blanks = messy.missing(result["mo"])
    waiting = [q for q in asked if q["state"] == "Not mentioned"]
    told = explain.explain(result, joined)
    done_keys = {e["key"]: e for e in events if e["kind"] == "action"}
    is_done = lambda key: done_keys.get(key, {}).get("state") in ("Done", "Not needed")
    followed = leads.build(events)
    opened, late = [x for x in followed if x["open"]], [x for x in followed if x["late"]]
    in_hand, led = {x["action"] for x in opened if x["action"]}, {x["action"] for x in followed if x["action"] and not x["open"]}  # suggested actions that became leads
    ids = {q["id"] for q in asked}
    actions = [a for a in told["actions"] if AS_QUESTION.get(a["key"]) not in ids and not (a["key"] == "time" and {"time_band", "date"} & set(blanks))]
    left = [a for a in actions if not is_done(a["key"]) and a["key"] not in led]
    todo, finished = [a for a in left if a["key"] not in in_hand], [e for e in done_keys.values() if e["state"] in ("Done", "Not needed") and not e["key"].startswith("stage_")]
    undecided = [j for j in joined if decided.get(j["case"], {}).get("state") not in ("confirmed", "rejected")]
    unchecked = [e for e in evidence if e["status"] == "Not reviewed"]
    asked_for, reviewed = _newest(events, "review_request"), _newest(events, "reviewed")
    waiting_review = bool(asked_for and (not reviewed or reviewed["id"] < asked_for["id"]))
    closed = case["status"] == "closed"
    count = len(waiting) + len(blanks) + open_numbers
    closed_at = (_newest(events, "closed") or {}).get("id", 0) if closed else 0
    new_info = [e for e in events if e.get("after_closing") and e["id"] > closed_at] if closed else []
    age = days_since(result["mo"].get("date") or case["made_at"])
    fresh = age is None or age <= VIDEO_DAYS
    soon = [a for a in left if a["soon"] and fresh]  # also when a lead is open: the video is not collected yet
    unled = [a for a in soon if a["key"] not in in_hand]
    ready = {"recorded": True, "details": count == 0 or is_done("stage_details"), "evidence": is_done("stage_evidence") or bool(evidence) and not unchecked and not soon,
             "links": not undecided, "review": bool(reviewed) and not waiting_review, "closed": closed}
    say = {"recorded": f"By {case['made_by']}", "details": "Finished" if ready["details"] else f"{count} to ask", "links": f"{len(undecided)} to review" if undecided else f"{len(joined)} reviewed" if joined else "None found",
           "evidence": f"{len(unchecked)} to check" if unchecked else f"{len(evidence)} checked" if evidence else "Finished" if ready["evidence"] else "None added", "review": "Waiting" if waiting_review else "Done" if reviewed else "Not sent", "closed": "Closed" if closed else "Open"}
    first = "review" if waiting_review else next((key for key, _ in STAGES if not ready[key]), "closed")
    stages = [{"key": key, "name": name, "done": ready[key], "now": key == first and not closed, "say": say[key]} for key, name in STAGES]

    # The next step: what can be lost first, then what is strongest, then the rest
    def step(text, why, tab, **more): return {"text": text, "why": why, "tab": tab, **more}
    strong = [j for j in undecided if j["kind"] in ("exact", "partial")]
    if closed: after = step("Decide if the case should be reopened", f"{len(new_info)} new {'item was' if len(new_info) == 1 else 'items were'} added after it was closed.", "timeline") if new_info else None
    elif waiting_review: after = step("A supervisor should review this case", f"{asked_for['who']} sent it for review.", "timeline")
    elif late: after = step(late[0]["task"], f"This lead is with {late[0]['officer']} and is {late[0]['late']} day{'' if late[0]['late'] == 1 else 's'} late.", "leads")
    elif unled: after = step(unled[0]["text"], unled[0]["why"], "evidence", key=unled[0]["key"])
    elif strong: after = step(f"Review the possible connection with {strong[0]['case']}", strong[0]["proof"] + ". It is not verified.", "similar")
    elif not ready["details"]: after = step(f"Ask the remaining {count} question{'' if count == 1 else 's'}", "Each answer makes the comparison with other cases better.", "questions")
    elif unchecked: after = step(f"Check the evidence \u201c{unchecked[0]['name']}\u201d", "Someone other than the person who added it should check it.", "evidence")
    elif undecided: after = step(f"Review the possible connection with {undecided[0]['case']}", undecided[0]["means"], "similar")
    elif todo: after = step(todo[0]["text"], todo[0]["why"], "overview", key=todo[0]["key"])
    elif opened: after = step(opened[0]["task"], f"This lead is with {opened[0]['officer']}, due {messy.nice_date(opened[0]['due'])}.", "leads")
    elif not ready["review"]: after = step("Send the case for supervisor review", "The questions, evidence and connections are finished.", "timeline")
    else: after = step("Decide if the case can be closed", "A supervisor has reviewed it.", "timeline")

    last = events[-1]["at"] if events else case["made_at"]
    quiet = days_since(last)
    attention = []
    if new_info: attention.append(("New information after closing", "Decide if it should be reopened"))
    if waiting_review: attention.append(("Waiting for supervisor review", f"Sent by {asked_for['who']}"))
    if not closed and late: attention.append((f"{len(late)} overdue lead{'' if len(late) == 1 else 's'}", f"{late[0]['task']} ({late[0]['officer']})"))
    if not closed and strong: attention.append(("Shared number to check", f"With {strong[0]['case']}"))
    if not closed and soon and age is not None: attention.append(("Camera video not collected", f"{age} day{'' if age == 1 else 's'} since the incident" if result["mo"].get("date") and age else "Registered recently, the date of theft is not known" if not result["mo"].get("date") else "It happened today"))
    if not closed and quiet is not None and quiet >= QUIET_DAYS: attention.append(("No activity", f"For {quiet} days"))
    assigned = _newest(events, "assigned")
    return {"stages": stages, "stage": next(s for s in stages if s["key"] == first) if not closed else stages[-1], "steps_done": sum(ready[k] for k, _ in STAGES[:5]), "next": after, "todo": todo, "finished": finished, "waiting": count,
            "questions": waiting, "blanks": blanks, "undecided": undecided, "decided": decided, "unchecked": unchecked, "new_info": new_info, "attention": attention, "waiting_review": waiting_review,
            "pending": 0 if closed else (count > 0 and not ready["details"]) + len(undecided) + len(unchecked) + len(todo) + len(opened) + waiting_review, "leads": followed, "last": last, "age": age, "fresh": fresh, "officer": assigned["to"] if assigned else case["made_by"], "told": told, "asked": asked}


def activity(history, days=14):
    """[(day, by officers, automatic)] for the last days, oldest first."""
    from datetime import timedelta
    today, found = datetime.now().date(), {}
    for events in history.values():
        for e in events: found.setdefault(e["at"][:10], [0, 0])[bool(e.get("auto"))] += 1
    return [((today - timedelta(days=n)).isoformat(), *found.get((today - timedelta(days=n)).isoformat(), [0, 0])) for n in range(days - 1, -1, -1)]
