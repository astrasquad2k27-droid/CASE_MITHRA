"""CONNECT: possible connections between cases, with the proof and the differences. Cases are never joined.

exact    the same full number is written in both records
partial  part of a number fits, or one character differs
similar  the method and other details score 85 or more
The same area, time or kind of property alone is never shown as a connection."""
import re

from parts import clues, fir, grouper, linker, matcher, rules

NAMES = {"suspect_vehicle": "vehicle number", "suspect_phone": "phone number", "suspect_account": "account or UPI", "property_id_no": "number of the property"}
MEANS = {"exact": "The same number is in both records. It may have been lent, hired, sold or stolen.", "partial": "The numbers may be the same. Check the official record.",
         "similar": "The way of working is similar. Different people can use the same method."}
MEANS["pattern"] = "The method and the description fit together. It may be the same people, or different people who look and work alike."
VERIFY = {"pattern": "Compare the descriptions, dates and videos with the officer of the other case.", "exact": "Check who used this number on each date.", "partial": "Ask for the full number, then check the official record.", "similar": "Compare the descriptions and evidence with the officer of the other case."}
FIELDS = {**rules.FIELDS, "area": "Area"}


def compare(mine, other):
    """Every detail side by side: [{"name", "mine", "other", "state"}]. state is same, different or unknown."""
    lines = []
    for field, name in FIELDS.items():
        a, b = mine.get(field, ""), other.get(field, "")
        lines.append({"name": name, "mine": rules.pretty(a), "other": rules.pretty(b), "state": "unknown" if not (a and b) else "same" if a == b else "different"})
    return lines


PEOPLE = {"count": "Number of people", "face": "Face covered with", "clothes": "Clothes", "vehicle": "Vehicle used", "approach": "How they came", "direction": "Went towards"}


PART = {"count": "number of people", "face": "face cover", "clothes": "clothes", "vehicle": "vehicle", "approach": "way of coming", "direction": "direction"}  # the same, inside a sentence


def compare_people(mine, other):
    """The people and the vehicle side by side, from the words of both complaints and the answers."""
    a, b, lines = fir.profile(mine), fir.profile(other), []
    for key, name in PEOPLE.items():
        x, y = a.get(key, {}).get("value", ""), b.get(key, {}).get("value", "")
        if x or y: lines.append({"name": name, "key": key, "mine": x or "Not found", "other": y or "Not found", "state": "unknown" if not (x and y) else "same" if x.lower() == y.lower() else "different"})
    return lines


def days_apart(mine, other):
    from datetime import date
    try: return abs((date.fromisoformat(mine.get("theft_date") or mine["mo"].get("date") or "") - date.fromisoformat((other.get("theft_date") or other.get("date_from") or "")[:10])).days)
    except ValueError: return None


def points(mine, other):
    """How the score was made: [(detail, points)]. The parts add up to the score before rounding."""
    total = sum(rules.WEIGHTS.values()) + rules.NEAR
    _, why, hit = rules.compare(mine["mo"], other["mo"], grouper.position(mine), grouper.position(other))
    return [(rules.FIELDS[f], round(100 * rules.WEIGHTS[f] / total)) for f in hit] + ([("Within 5 km", round(100 * rules.NEAR / total))] if any("km apart" in w for w in why) else [])


def _line(kind, case, proof, mo, mine):
    people = compare_people(mine, case)
    details = compare(mo, case["mo"]) + people
    apart = days_apart(mine, case)
    return {"points": points(mine, case), "score": _score(mine, case), "days": apart, "status": case.get("status", ""), "people": [PART[p["key"]] for p in people if p["state"] == "same"],"kind": kind, "case": case["record_id"], "date": case.get("theft_date") or case.get("date_from", ""), "station": case.get("police_station") or "This app", "proof": proof, "details": details,
            "same": [d["name"] for d in details if d["state"] == "same"], "different": [d["name"] for d in details if d["state"] == "different"], "unknown": [d["name"] for d in details if d["state"] == "unknown"],
            "means": MEANS[kind], "check": VERIFY[kind]}


def for_case(result, cases):
    """Connections of the case on the screen: exact ones first, then partial, then similar."""
    by_id, mo, found, me = {c["record_id"]: c for c in cases}, result["mo"], [], result["case"]
    for a, b, field, number in result["links"]:
        found.append(_line("exact", by_id[b if a == "NEW" else a], f"Same {NAMES[field]} {linker.hide_number(number)}", mo, me))
    mine = _tidy(result["case"].get("property_id_no"))
    if mine:
        found += [_line("exact", c, f"Same {NAMES['property_id_no']} {linker.hide_number(mine)}", mo, me) for c in cases if c["record_id"] != result.get("saved_as") and _tidy(c.get("property_id_no")) == mine]
    seen = {f["case"] for f in found}
    for p in result["possible"]:
        if p["case"] not in seen:
            found.append(_line("exact" if "is the same number" in p["text"] else "partial", by_id[p["case"]], p["text"], mo, me))
    for m in result["matches"]:
        if m["score"] >= matcher.STRONG: found.append(_line("similar", m["case"], f"Score {m['score']} of 100", mo, me))
    seen = {f["case"] for f in found}
    if mo.get("method"):  # the same method and two matching points about the people or the vehicle. Place or theft type alone never counts
        for c in cases:
            if c["record_id"] in seen or c["mo"].get("method") != mo["method"] or _score(me, c) < matcher.WEAK: continue
            people = compare_people(me, c)
            same = [p for p in people if p["state"] == "same"]
            if len(same) >= 2 and any(p["key"] in ("face", "clothes", "vehicle") for p in same) and sum(p["state"] == "different" for p in people) < len(same):
                found.append(_line("pattern", c, "Same method, and the same " + ", ".join(PART[p["key"]] for p in same), mo, me))
    order = {"exact": 0, "partial": 1, "pattern": 2, "similar": 3}
    return sorted(found, key=lambda f: (order[f["kind"]], -f["score"]))


def _tidy(number):
    return re.sub(r"[^A-Z0-9]", "", str(number or "").upper())


def _score(a, b):
    return rules.compare(a["mo"], b["mo"], grouper.position(a), grouper.position(b))[0]


def shared_numbers(cases):
    """Pairs of cases with the same full number: [{"a", "b", "what", "number", "details"}]."""
    by_id = {c["record_id"]: c for c in cases}
    pairs = [(a, b, NAMES[field], number) for a, b, field, number in linker.find_links(cases)]
    owners = {}
    for c in cases:
        if _tidy(c.get("property_id_no")): owners.setdefault(_tidy(c["property_id_no"]), []).append(c["record_id"])
        for f in ("suspect_vehicle", "suspect_phone"):  # stolen in one case, used by the thief in another
            if _tidy(c.get(f)): owners.setdefault(_tidy(c[f]), []).append(c["record_id"])
    known = {(a, b) for a, b, *_ in pairs}
    for number, ids in owners.items():
        ids = sorted(set(ids))
        pairs += [(a, b, "number of the property", number) for i, a in enumerate(ids) for b in ids[i + 1:] if (a, b) not in known]
    return [{"a": a, "b": b, "what": what, "number": linker.hide_number(number), "details": compare(by_id[a]["mo"], by_id[b]["mo"])} for a, b, what, number in pairs]


def series(cases):
    """Groups of similar cases with their weak points: which pair is least alike, and which case with the same method was left out."""
    found = {}
    for case, number in zip(cases, grouper.find_groups(cases)):
        if number != -1: found.setdefault(number, []).append(case)
    result = []
    for number, group in sorted(found.items(), key=lambda g: -len(g[1])):
        pairs = sorted(((_score(a, b), a["record_id"], b["record_id"]) for i, a in enumerate(group) for b in group[i + 1:]), reverse=True)
        ids, methods = {c["record_id"] for c in group}, {c["mo"].get("method") for c in group}
        left = [(max(_score(c, g) for g in group), c["record_id"]) for c in cases if len(methods) == 1 and c["mo"].get("method") in methods and c["record_id"] not in ids]
        days = sorted(d for d in ((c.get("theft_date") or c.get("date_from") or "") for c in group) if d)
        result.append({"number": number + 1, "cases": group, "shared": grouper.group_reasons(group), "pairs": pairs, "weakest": pairs[-1], "left_out": sorted(left, reverse=True),
                       "stations": sorted({c.get("police_station") or "This app" for c in group}), "first": days[0] if days else "", "last": days[-1] if days else ""})
    return result


def graph(group):
    """Dots and lines for one series. Only pairs with 85 or more are joined, the strongest first, as DBSCAN sees them."""
    return {"nodes": [{"id": c["record_id"], "label": c["record_id"]} for c in group["cases"]],
            "edges": [{"from": a, "to": b, "kind": "similar", "label": f"Score {s} of 100, so they are close"} for s, a, b in group["pairs"] if s >= matcher.STRONG]}
