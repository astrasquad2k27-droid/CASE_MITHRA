"""EXPLAIN: what could explain this case? It tests a short written list of explanations against the facts.

facts()     what we know, each with its source and the exact words
RULES       what each fact says about each explanation: "for" or "against", with a reason
explain()   the table, what is missing, what to check next, and the trace
It never names a person, gives a percentage or picks a winner. Every rule is here, so anyone can check it."""
import re

from parts import fir, intake, matcher, messy, rules
from parts.clues import _words_around

VERSION = "rules 1.0"
EXPLANATIONS = {
    "series": "The same people as in earlier cases",
    "common": "Different people using a common method",
    "unplanned": "An unplanned theft, because the chance was there",
    "knew": "Someone who knew the place or the owner's plans",
    "other_time": "The property went missing at another time",
    "taken": "Taken by someone unknown",
    "lost": "Lost or dropped",
    "misplaced": "Kept somewhere and not found yet",
    "given": "Taken by or given to someone the owner knows",
    "record": "A mistake in a list or register",
}
TRICK = ("fake_staff", "fake_police", "fake_buyer", "borrowed_call", "asked_address", "helper", "distraction", "drink", "rented")
FORCE = ("lock_broken", "back_door", "front_lock_away", "shutter", "roof", "gate_lock", "store_lock")
CHANCE = ("key_left", "unattended", "charging", "sleeping", "open_window", "crowd", "pickpocket")
DIRECT = ("bike_snatch", "bike_pull", "borrowed_call", "fake_buyer", "asked_address", "drink", "rented", "helper", "on_foot")  # the owner was there when it happened
RULES = {
    "number": {"series": ("for", "The same number is in an earlier case."), "common": ("against", "A shared number is hard to explain by chance.")},
    "method": {"series": ("for", "Earlier cases used the same method."), "common": ("for", "Many people can use the same method.")},
    "people": {"series": ("for", "The people or the vehicle were described in the same way, and the method was the same.")},
    "described": {"series": ("for", "The people were described in the same way in those cases.")},
    "near": {"series": ("for", "Those cases with the same method were close by.")},
    "trick": {"unplanned": ("against", "A prepared story needs planning.")},
    "force": {"unplanned": ("against", "Breaking in usually needs a tool or some planning."), "knew": ("against", "Someone with a key would not need to break in."), "other_time": ("against", "The damage points to one event.")},
    "chance": {"unplanned": ("for", "The property was easy to take at that moment.")},
    "no_force": {"knew": ("for", "Nothing was broken, so the person may have had a way in."), "other_time": ("for", "With no damage, the time of the loss is not certain.")},
    "away": {"knew": ("for", "Someone may have known that nobody was there.")},
    "noticed": {"other_time": ("for", "The loss was noticed later. Nobody describes the moment it was taken.")},
    "after_visit": {"other_time": ("against", "The complaint says it was missing after a visit.")},
    "present": {"other_time": ("against", "The owner was there when it was taken.")},
    "word_lost": {"lost": ("for", "The person says it was lost, or that it fell.")},
    "word_misplaced": {"misplaced": ("for", "The person is not sure where it was kept.")},
    "word_given": {"given": ("for", "The person mentions someone they know.")},
    "word_record": {"record": ("for", "A stock list or register is mentioned.")},
}
# what to do, the missing information it fills, which explanations its answer could separate, and if it can be lost soon
ACTIONS = [
    ("cctv", "Collect camera video {where} for {when}", "It may be deleted soon.", set(EXPLANATIONS) - {"record"}, True),
    ("last_seen", "Ask when the property was last definitely there", "It shows if it went missing at this time or earlier.", {"other_time", "lost", "misplaced", "given", "record"}, False),
    ("office", "Ask the office they named if any staff visited that day", "It confirms or removes the false staff story.", {"series", "common", "other_time"}, False),
    ("officers", "Compare the descriptions with the officers of {cases}", "It tests if this is one series or only the same method.", {"series", "common"}, False),
    ("number", "Ask about any vehicle, phone or UPI they used, even part of a number", "A shared number is the strongest link.", {"series", "common"}, False),
    ("owner", "Check who used the shared number on each date", "It may have been lent, hired, sold or stolen.", {"series", "common"}, False),
    ("who_knew", "Ask who knew where the property was kept, or that nobody was there", "It tests if the person knew the place.", {"knew", "unplanned"}, False),
    ("route", "Search the route and ask the lost property office", "It may have been handed in.", {"lost", "misplaced"}, False),
    ("ask_person", "Ask the person the owner mentioned", "They may have the property.", {"given"}, False),
    ("stock", "Check the register against bills and delivery notes", "The list may be wrong.", {"record"}, False),
    ("serial", "Find the bill or box, and note the serial or IMEI number", "It identifies the property if it is found.", {"lost", "given"}, False),
    ("time", "Ask for the exact date and time", "It is needed for the video and the timeline.", set(), False),
    ("clash", "Ask again about the statements that do not fit together", "The app does not decide which one is right.", {"other_time"}, False),
]


def facts(result, connections=()):
    """[{"id", "kind", "text", "source", "words", "made_by"}]. made_by says if a person said it or the app worked it out."""
    case, mo, found = result["case"], result["mo"], []
    text, method = messy.fix_spelling(fir.story(case.get("fir_contents", ""))), mo.get("method")

    def add(kind, line, source="Complaint", words="", made_by="Said in the complaint"):
        found.append({"id": f"F{len(found) + 1}", "kind": kind, "text": line, "source": source, "words": fir.exact(words, case.get("fir_contents", "")), "made_by": made_by})

    def said(look):
        m = re.search(look, text, re.I)
        return _words_around(text, *m.span()) if m else ""

    app = "Found by the app"
    if result.get("linked"):
        add("number", "A vehicle, phone or account number is also in an earlier case", "Complaint and " + ", ".join(result["linked"][:3]), made_by=app)
    same = [m for m in result["matches"] if method and m["score"] >= matcher.WEAK and m["case"]["mo"].get("method") == method]
    ids = lambda group: "Complaint and " + ", ".join(m["case"]["record_id"] for m in group)
    if method:
        words = intake.words_for("method", mo, case.get("fir_contents", ""))
        if same:
            add("method", f"Same method as earlier cases: {rules.pretty(method)}", ids(same), words, app)
            described = [m for m in same if mo.get("seen") and m["case"]["mo"].get("seen") == mo["seen"]]
            if described: add("described", f"Same description: {rules.pretty(mo['seen'])}", ids(described), intake.words_for("seen", mo, case.get("fir_contents", "")), app)
            near = [m for m in same if any("km apart" in r for r in m["reasons"])]
            if len(near) >= 2: add("near", f"{len(near)} of those cases were within 5 km", ids(near), intake.words_for("area", mo, case.get("fir_contents", "")), app)
        alike = [c for c in connections if c["kind"] == "pattern"]
        if alike: add("people", "The method and the description fit an earlier case: " + ", ".join(alike[0]["people"]), "Complaint and " + ", ".join(c["case"] for c in alike[:3]), made_by=app)
        by = "Read by the app" if words else "Chosen by an officer or the AI"
        for kind, group, line in (("trick", TRICK, "They used a prepared story"), ("force", FORCE, "A lock, door or roof was broken"), ("chance", CHANCE, "The property was easy to reach at that moment")):
            if method in group: add(kind, f"{line}: {rules.pretty(method)}", words=words, made_by=by)
        if method == "no_forced_entry": add("no_force", "No lock or door was broken", words=words, made_by=by)
        if method in DIRECT: add("present", "The owner was there when it was taken", words=words, made_by=by)
    away = said(r"\b(out of (town|station)|not (at|in) home|empty house|house was (empty|locked)|(at|to) (a |my |our )?(\w+'?s? )?(wedding|function|native place|village)|oorelli\w*|not in station)\b")
    if away: add("away", "Nobody was at the place", words=away)
    visit = said(r"\bafter (they|he|she|that|the \w+) (left|went|going|had gone)\b|\bafter going\b")
    if visit: add("after_visit", "It was missing after a visit", words=visit)
    elif method not in DIRECT and mo.get("theft_type") in intake.INDOORS + ("Luggage theft",) and method not in FORCE:
        add("noticed", "The loss was noticed later", words=said(r"\b(missing|gone|not there|not in)\b"))
    for why in mo.get("doubt_why") or []: add("word_" + why, {"lost": "The person says it may be lost", "misplaced": "The person is not sure where it was kept", "given": "Someone the owner knows is mentioned", "record": "A list or register is mentioned"}[why], words=said(messy.UNSURE[why]))
    return found


def explain(result, connections=()):
    known, mo = facts(result, connections), result["mo"]
    raised = {e for f in known for e in RULES[f["kind"]]}
    if mo.get("doubt"): raised.add("taken")  # theft stays possible, even when no fact shows it
    rows = []
    for key in EXPLANATIONS:
        if key not in raised: continue  # shown only when a fact speaks for it or against it
        cells = [{"fact": f["id"], "mark": RULES[f["kind"]].get(key, ("", ""))[0], "why": RULES[f["kind"]].get(key, ("", "This fact says nothing about it."))[1]} for f in known]
        rows.append({"key": key, "name": EXPLANATIONS[key], "cells": cells, "for": sum(c["mark"] == "for" for c in cells), "against": sum(c["mark"] == "against" for c in cells)})
    rows.sort(key=lambda r: r["against"])  # fewest facts against first. Rows with the same count stay in the written order.
    shown = {r["key"] for r in rows}
    for f in known:
        backs = [r["name"] for r in rows if RULES[f["kind"]].get(r["key"], ("",))[0] == "for"]
        f["note"] = f"Does not separate: {' / '.join(backs)}" if len(backs) > 1 else ""
    checks = intake.check(result["case"])
    return {"facts": known, "rows": rows, "checks": checks, "clashes": intake.clashes(result["case"]), "actions": actions(result, known, shown, checks), "version": VERSION,
            "trace": trace(result, known, rows, connections)}


def actions(result, known, shown, checks):
    """Next checks. First what can be lost soon, then what separates the most explanations that are still open."""
    mo, kinds, blank = result["mo"], {f["kind"] for f in known}, {c["key"] for c in checks if c["state"] != "said"}
    old = [m["case"]["record_id"] for m in result["matches"] if mo.get("method") and m["score"] >= matcher.WEAK and m["case"]["mo"].get("method") == mo["method"]]
    none = re.search(r"\bno (cctv|cc ?cameras?|cameras?)\b", result["case"].get("fir_contents", ""), re.I)
    useful = {"cctv": True, "last_seen": "last_seen" in blank and "present" not in kinds, "office": mo.get("method") == "fake_staff", "officers": bool(old), "number": "number" in blank and not mo.get("doubt"), "owner": "number" in kinds,
              "who_knew": "knew" in shown, "route": "lost" in shown or "misplaced" in shown, "ask_person": "given" in shown, "stock": "record" in shown, "serial": "serial" in blank, "time": "time" in blank, "clash": bool(intake.clashes(result["case"]))}
    where = f"near the {rules.pretty(mo['place']).lower()}" if mo.get("place") else "near the place"
    if mo.get("area"): where += f" in {mo['area']}"
    when = mo.get("clock") or ("the " + rules.pretty(mo["time_band"]).lower() if mo.get("time_band") else "the reported time")
    found = []
    for key, text, why, splits, soon in ACTIONS:
        if not useful[key]: continue
        tests = [EXPLANATIONS[e] for e in EXPLANATIONS if e in splits & shown]
        if key == "cctv" and none: text = "Ask shops and neighbours on the road for camera video {where} for {when}"
        found.append({"key": key, "text": text.format(where=where, when=when, cases=", ".join(old[:3])), "why": why, "tests": tests, "soon": soon})
    return sorted(found, key=lambda a: (not a["soon"], -len(a["tests"])))


def trace(result, known, rows, connections):
    """The real steps for this case, in order. The page only shows them."""
    mo, best = result["mo"], result["matches"][0] if result["matches"] else None
    read = [f"{rules.FIELDS[f]}: {rules.pretty(mo[f])}" for f in rules.FIELDS if mo.get(f)]
    kinds = [c["kind"] for c in connections]
    steps = [("Reader", f"Found {len(read)} of {len(rules.FIELDS)} details. " + "; ".join(read) if read else "Found no clear details."),
             ("Matcher", f"Compared them with every older case. The best is {best['case']['record_id']} with {best['score']} of 100. {rules.pretty(result['level'])}." if best else "There are no older cases."),
             ("Linker", f"Found a shared number in {len(result['linked'])} case{'' if len(result['linked']) == 1 else 's'}." if result.get("linked") else "Found no shared vehicle, phone or account number."),
             ("Connections", f"{kinds.count('exact')} exact, {kinds.count('partial')} partial, {kinds.count('pattern')} with matching people and {kinds.count('similar')} similar."),
             ("Explanations", f"Tested {len(known)} fact{'' if len(known) == 1 else 's'} against {len(EXPLANATIONS)} explanations. {len(rows)} {'is' if len(rows) == 1 else 'are'} worth showing." if rows else "The facts do not point to any explanation yet.")]
    return [{"stage": a, "text": b} for a, b in steps]
