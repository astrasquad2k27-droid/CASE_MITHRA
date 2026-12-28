"""MEMBER 1: clues. Finds every useful clue in the complaint and compares it with older cases.

find_clues()  small facts an officer can follow, each with the words it came from and one hint
pattern()     what older cases with the same method have in common, and how this case fits
It uses rules only. A clue is something to check, never proof."""
import re
from collections import Counter

from parts import fir, messy
from parts.rules import pretty

NUMBER = r"(one|two|three|four|five|2|3|4|5|oka|iddaru|mugguru|naluguru)"
PERSON = r"(men|man|persons?|people|boys?|ladies|lady|women|woman|members?|youths?|abbai|abbailu|ammayi|vyakti)"
# name, words to look for, hint for the officer
CLUES = [
    ("People", rf"\b{NUMBER} (young |unknown |other )?{PERSON}\b|\b(iddaru|mugguru|naluguru)\b", "Ask about height, age, clothes and the language they spoke."),
    ("Face or head covered", r"\b(helmets?|masks?|caps?|scar(f|ves)|monkey cap)\b", "Ask about the colour, stickers or any mark on it."),
    ("Vehicle they used", r"\b(on|in|by|came on|with) (a |an |his |their )?(\w+ )?(bike|scooter|car|auto|van|pulsar|activa|splendor|motorcycle)\b|\b(bike|scooter|car|auto|van|pulsar|activa) (\w+ )?(meeda|medha|meda|lo)\b",
     "Ask about colour, model, damage, stickers and part of the number."),
    ("Which way they went", r"\b(towards?|(they|he|she) went to|escaped to|fled to|ran to|ran into|ran away|ran|fled|escaped)\b|\b(vaipu|paaripoya\w*|vellipoya\w*)\b", "Check cameras on that road, in order of time."),
    ("What they said", r"\b(said|told|saying|asked|claimed|pretended|posing)\b|\b(ani (chepp?i\w*|antu)|adig(i|aru|adu))\b", "Write their exact words. Thieves often repeat the same story."),
    ("Phone call or message", r"\b(call(ed)?|phoned|whatsapp|message|olx|sms)\b|call chesadu", "Ask for the number, the time and any screenshot."),
    ("Money sent", r"\b(upi|paytm|phonepe|gpay|google pay|bank|atm|transfer(red)?|paid)\b", "Ask for the payment screenshot and the receiver's ID."),
    ("Camera", r"\b(cctv|cc ?camera|cc cameras|camera|cameras)\b", "Ask for the video soon, because old video gets deleted."),
    ("Someone may have seen", r"\b(neighbou?rs?|watchman|security guard|witness(es)?|passers?.?by|shop ?keeper|conductor)\b", "Speak to this person separately and soon."),
    ("Marks left behind", r"\b(broken|broke|cut|forced|removed|tyre marks|footprints?|left behind|dropped|virig\w*|pagal\w*|pagil\w*)\b", "Take photos before anyone cleans or repairs it."),
    ("Nobody was home", r"\b(out of (town|station)|went to (our |my |the )?(village|native|wedding|function|trip)|locked for|on a trip|oorelli\w*)\b", "Ask who knew the house was empty."),
    ("Owner was asleep", r"\b(asleep|sleeping|slept|dozed|nidrapo\w*|padukunna\w*)\b", "Ask when they slept and when they noticed."),
    ("Suspicious before the theft", r"\b(yesterday|earlier|before|previous day|last week|few days)\b.{0,40}\b(came|saw|visited|asking|roaming|watching)\b", "Ask who came, and what they wanted to know."),
]
NEGATIVE = r"\b(no|not|nobody|without|never|didn'?t|did not|don'?t|ledu|levu)\s+(\w+\s+){0,2}$"


def _words_around(text, start, end):
    """A short piece of the complaint around the clue, cut at full stops and whole words."""
    left = max(text.rfind(c, 0, start) for c in ".;\n") + 1
    stops = [i for i in (text.find(c, end) for c in ".;\n") if i != -1]
    left, right = max(left, start - 45), min(stops + [len(text), end + 45])
    while left > 0 and text[left - 1].isalnum() and text[left].isalnum(): left += 1
    while right < len(text) and text[right].isalnum() and text[right - 1].isalnum(): right -= 1
    return " ".join(text[left:right].split()).strip(" ,")


def find_clues(text):
    """Return [{"name", "words", "hint"}]. The words come from the complaint, with only spelling corrected."""
    text, found = messy.fix_spelling(text), []
    for name, look, hint in CLUES:
        for m in re.finditer(look, text, re.I):
            if re.search(NEGATIVE, text[:m.start()], re.I): continue  # "no camera" is not a camera clue
            around = _words_around(text, *m.span())
            if name == "Which way they went" and m[0].lower().startswith("toward") and re.search(r"\b(i|we|she|he) (was|were|started|had started) (\w+ ){0,2}(walking|going|returning|walk)\b", around, re.I): continue  # the complainant's own walk
            if name == "Money sent" and m[0].lower() in ("bank", "atm") and not re.search(r"\b(account|transfer\w*|sent|debited|otp|paid|deposit\w*)\b", around, re.I): continue  # a visit to a bank
            found.append({"name": name, "words": _words_around(text, *m.span()), "hint": hint})
            break
    return found


def pattern(mo, cases):
    """Compare with older cases of the same method. If there are too few, use the same theft type."""
    for field in ("method", "theft_type"):
        same = [c for c in cases if mo.get(field) and c["mo"].get(field) == mo[field]]
        if len(same) >= 3: break
    else:
        return None
    lines = []
    for name, label in (("time_band", "Time of day"), ("area", "Area"), ("place", "Place"), ("seen", "Person seen"), ("day", "Day")):
        values = Counter(c.get("occurrence_day") if name == "day" else c["mo"].get(name) for c in same)
        values.pop("", None); values.pop(None, None)
        if not values: continue
        top, times = values.most_common(1)[0]
        if times < 2 or times / len(same) < .25: continue  # not common enough to call it a pattern
        mine = messy.day_name(mo.get("date")) if name == "day" else mo.get(name)
        lines.append({"label": label, "usual": pretty(top), "times": times, "fit": "same" if mine == top else "different" if mine else "not known", "mine": pretty(mine) if mine else ""})
    return {"by": field, "name": pretty(mo[field]), "count": len(same), "lines": lines}


def _tidy(number):
    text = re.sub(r"[^A-Z0-9]", "", str(number or "").upper())
    plate = re.search(messy.FULL_PLATE, text)
    return plate[0] if plate else text


def _part_fits(part, plate):
    """"7788" fits the end of a plate. "AP711B" fits when its letters and digits come in the same order."""
    if part.isdigit(): return plate.endswith(part) or (len(part) == 4 and part in plate)
    if part[:2].isalpha() and part[:2] != plate[:2]: return False
    letters = iter(plate)
    return len(part) >= 5 and all(letter in letters for letter in part)


def possible_numbers(case, cases):
    """Older cases whose vehicle number may be the same as this one. These are hints: they never change the lead level."""
    mine = [_tidy(n) for n in [case.get("suspect_vehicle"), *case.get("other_vehicles", [])] if n]
    parts, found = [p for p in [case.get("partial_vehicle"), *case.get("other_parts", [])] if p], []
    for old in cases:
        for owner, number in [("thief", old.get("suspect_vehicle")), ("stolen", old.get("property_id_no"))] + [("thief", n) for n in old.get("other_vehicles", [])]:
            plate = _tidy(number)
            if not re.fullmatch(messy.FULL_PLATE, plate): continue
            fits = [p for p in parts if _part_fits(p, plate)]
            if fits: why = "fits the part " + " and ".join(fits)
            elif plate in mine and owner == "stolen": why = "is the same number"
            elif any(len(m) == len(plate) and sum(a != b for a, b in zip(m, plate)) == 1 for m in mine): why = "is different by only one letter or digit"
            else: continue
            whose = "The vehicle stolen in" if owner == "stolen" else "The thief's vehicle in"
            found.append({"case": old["record_id"], "text": f"{whose} {old['record_id']} {why}"})
            break
    return found
