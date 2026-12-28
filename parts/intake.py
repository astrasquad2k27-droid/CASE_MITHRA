"""INTAKE: is the complaint complete? Shows what was said, what is missing or unclear, and what to ask.

words_for()  the exact words of the complaint that gave a detail, so every detail can be traced
check()      one line for each useful piece of information: said, not said, or unclear
clashes()    things in the complaint that do not fit together
It uses rules only and never fills a blank. A missing answer never stops the officer from recording a complaint."""
import re

from parts import fir, messy, rules
from parts.clues import _words_around

TIME_WORDS = {"early_morning": r"early morning|dawn|sunrise|thellavaru", "morning": r"morning|breakfast|poddunna|udayam", "afternoon": r"afternoon|noon|lunch|madhya\w+",
              "evening": r"evening|sunset|dusk|sayantram", "night": r"night|midnight|dinner|raatri|ratri"}
CLOCK = r"\b\d{1,2}(?:[:.]\d{2})?\s*(?:am|pm)\b"


def words_for(field, mo, text):
    """The words behind a detail, or "" when an officer or the AI gave it and the words are not found."""
    value, fixed = mo.get(field), messy.fix_spelling(fir.story(text))
    if not value: return ""
    if field == "method": looks = [t[value] for t in (rules.METHODS, messy.MORE_METHODS, messy.LAST_METHODS) if value in t]
    elif field == "place": looks = [rx for name, rx in rules.PLACES if name == value]
    elif field == "seen": looks = [rx for name, rx in rules.SEEN if name == value]
    elif field == "theft_type": looks = [rx for name, rx in rules.TYPES + messy.MORE_TYPES if name == value]
    elif field == "time_band": looks = [CLOCK, TIME_WORDS.get(value, r"(?!)")]
    else: looks = [re.escape(value)]
    for look in looks:
        found = re.search(look, fixed, re.I)
        if found and found[0]: return _words_around(fixed, *found.span())
    broken = field == "method" and re.search(r"\b(lock|door|thalupu|taalam|thaalam)\b.{0,40}(open|cut|bro\w+|pagal\w*|virig\w*)", fixed, re.I)
    return _words_around(fixed, *broken.span()) if broken else ""


# name, what it is called, words that show it was said, the question, why it matters, needed for ("compare" or "investigate")
MORE = [
    ("describe", "Brand, colour or marks", r"\b(brand|model|colou?r|black|white|red|blue|grey|gray|silver|gold|scratch\w*|sticker\w*|dent|engrav\w*|redmi|samsung|vivo|realme|oneplus|iphone|activa|splendor|pulsar|shine|access|fz|honda|hero|bajaj)\b",
     "What brand, model and colour is it? Any marks?", "It helps to recognise the property if it is found.", "investigate"),
    ("serial", "Serial, IMEI or registration number", r"\b(imei|serial|chassis|engine number|registration)\b|(?<!\d)\d{15}(?!\d)", "Is there a bill, box or paper with its number?", "The same number in another record is the strongest link.", "compare"),
    ("value", "Value", r"(₹|\brs\.?|\brupees?\b|\binr\b|\bworth\b|\blakhs?\b)", "About how much is it worth?", "The legal procedure can depend on the value.", "investigate"),
    ("last_seen", "When it was last seen", r"\b(last (saw|seen|used|checked)|saw it (at|in|on)|was there (at|in|until|till))\b", "When was it last definitely there?",
     "It shows if the property went missing at that time or earlier.", "investigate"),
    ("witness", "Someone who saw it", r"\b(witness\w*|neighbou?rs?|watchman|guard|conductor|passers?.?by|saw (them|him|her|it)|eye.?witness\w*)\b", "Did anyone else see anything?", "A second person can support or correct the account.", "investigate"),
    ("cctv", "Cameras nearby", r"\b(cctv|cc ?cameras?|cameras?)\b", "Is there a camera nearby? Whose is it?", "Old video is often deleted, so ask for it soon.", "investigate"),
    ("entry", "How they got in", r"\b(door|window|roof|shutter|gate|grill|lock|ceiling)\b", "How did they get in and out?", "The way in is part of the method.", "compare"),
    ("papers", "Bill or other proof", r"\b(bill|receipt|invoice|papers|documents?|rc book|box)\b", "Is there a bill or photo of it?", "It shows whose property it is.", "investigate"),
]
MAIN = [
    ("theft_type", "What happened", "What happened to the property?", "It decides which older cases to compare.", "compare"),
    ("method", "How it was done", "How was it taken?", "The method is the most useful detail for finding similar cases.", "compare"),
    ("item", "What is missing", "What exactly is missing?", "It is needed to recognise the property.", "compare"),
    ("place", "Kind of place", "What kind of place was it?", "Similar thefts often happen in similar places.", "compare"),
    ("area", "Area", "Which area, and what landmark is near?", "It shows where to look for cameras and witnesses.", "compare"),
    ("time", "Date and time", "On which date and at what time?", "It is needed to ask for video and to build the timeline.", "compare"),
    ("seen", "Who was seen", "Was anyone seen? How did they look?", "Descriptions can support or weaken a link with older cases.", "compare"),
]
INDOORS = ("House theft", "Shop theft", "Temple theft", "Farm / site equipment theft")
NUMBERS = ("suspect_vehicle", "suspect_phone", "suspect_account")


def _time(mo, text):
    """Date and time together: (state, words)."""
    said = words_for("time_band", mo, text) or (messy.nice_date(mo.get("date")) if mo.get("date") else "")
    clock = mo.get("clock") or re.search(CLOCK, text, re.I)
    loose = re.search(r"\b(yesterday|today|last (night|week|month)|few days|recently|\d+ days? (ago|back))\b", text, re.I)
    if mo.get("date") and clock: return "said", said
    if mo.get("date") or clock or mo.get("time_band") or loose: return "unclear", said or (loose and loose[0]) or ""
    return "missing", ""


def check(case):
    """Return [{"key", "label", "state", "words", "question", "why", "need"}]. state is said, unclear or missing."""
    mo, text, lines = case["mo"], fir.story(case.get("fir_contents", "")), []
    for key, label, question, why, need in MAIN:
        if key == "time": state, words = _time(mo, text)
        else: state, words = "said" if mo.get(key) else "missing", words_for(key, mo, text)
        if key == "theft_type" and mo.get("doubt"):
            state, question, why = "unclear", "Did someone take it, or could it be lost, misplaced or given to someone?", "Missing property is not always theft."
        lines.append({"key": key, "label": label, "state": state, "words": words, "question": question, "why": why, "need": need})
    fixed = messy.fix_spelling(text)
    for key, label, look, question, why, need in MORE:
        if key == "entry" and mo.get("theft_type") not in INDOORS: continue
        found = re.search(look, fixed, re.I)
        said = bool(found) or (key == "serial" and case.get("property_id_no")) or (key == "describe" and mo.get("item") in rules.ITEMS and " " in mo["item"])
        lines.append({"key": key, "label": label, "state": "said" if said else "missing", "words": fir.exact(_words_around(fixed, *found.span()), text) if found else "", "question": question, "why": why, "need": need})
    if not any(case.get(f) for f in NUMBERS):
        part = case.get("partial_vehicle")
        lines.append({"key": "number", "label": "Vehicle, phone or account of the thief", "state": "unclear" if part else "missing", "words": f"part of a number: {part}" if part else "",
                      "question": "Did they use a vehicle, phone or UPI? Any part of the number?", "why": "A shared number is the strongest link between two cases.", "need": "compare"})
    return lines


def clashes(case):
    """Statements that do not fit together: [{"text", "question"}]. The app never decides which one is right."""
    mo, text, found = case["mo"], messy.fix_spelling(fir.story(case.get("fir_contents", ""))), []
    low = text.lower()
    clocks = list(dict.fromkeys(re.sub(r"\s+", " ", c.lower()) for c in re.findall(CLOCK, low)))
    for clock in clocks[:1]:
        band = rules._time(clock)
        other = [b for b, rx in TIME_WORDS.items() if re.search(rf"\b(in the|at|that|this|yesterday|last) ({rx})\b", low) and b != band]
        if other and not (band == "early_morning" and other == ["morning"]) and not (band == "night" and other == ["evening"]):
            found.append({"text": f"The complaint says {clock.upper()} and also \"{rules.pretty(other[0]).lower()}\".", "question": "Which time is right, or are these two different moments?"})
    city = re.search(r"\b(vijayawada|guntur|hyderabad|secunderabad|tirupati|nellore|kurnool|warangal|rajahmundry|kakinada|chennai|bengaluru|bangalore)\b", low)
    if city and mo.get("area"):
        found.append({"text": f"The complaint gives {mo['area']} and {city[0].capitalize()} together. This app knows {mo['area']} as an area of Visakhapatnam.", "question": "Which city and police station is it?"})
    if len(clocks) > 1 and not fir.is_formal(case.get("fir_contents", "")):
        found.append({"text": "Two or more times are mentioned: " + ", ".join(c.upper() for c in clocks[:3]) + ".", "question": "What happened at each time?"})
    if re.search(r"\bno (lock|door)[\w ]{0,15}(broken|damage)|\bnot broken\b|\bnothing (was )?broken\b", low) and re.search(r"\b(broke|cut|forced) (the |my |our )?(\w+ )?(lock|door)\b|\block was (broken|cut)\b", low):
        found.append({"text": "The complaint says a lock or door was broken, and also that nothing was broken.", "question": "What was broken, and what was not?"})
    if re.search(r"\b(no ?one|nobody) (saw|was seen|seen)\b|\bdid not see any ?(one|body)\b", low) and (mo.get("seen") or re.search(r"\b(two|three|one|a) (men|boys|man|boy|persons?|lady|ladies|women|woman) (came|were|was|on)\b", low)):
        found.append({"text": "The complaint says nobody was seen, but it also describes someone.", "question": "Who saw this person, and when?"})
    if mo.get("date"):
        day = messy.day_name(mo["date"])
        said = re.findall(r"\bon (monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", low)
        if said and day and day.lower() not in said:
            found.append({"text": f"The date given is a {day}, but the complaint says {said[0].capitalize()}.", "question": "Which day was it?"})
    return found
