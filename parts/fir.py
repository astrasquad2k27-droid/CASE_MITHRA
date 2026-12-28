"""FIR: reads a formal police complaint. It separates what happened from names, addresses and routine wording.

story()     the part about the event. Routine lines ("requested the police...") and personal particulars are left out,
            so they cannot be mistaken for the method, the place or the time
event()     date and time of the event, and when it was reported
sheet()     every fact for the case file, with the exact words, or "Not stated"
timeline()  the times that the complaint gives, in order
profile()   what the complaint says about the people and the vehicle. Used to compare cases, never to name anyone
Caste and religion are never shown, compared or sent to an AI."""
import re
from functools import lru_cache

from parts import messy

MONTHS = "january february march april may june july august september october november december".split()
DATE = r"\b(\d{1,2})[-/.](\d{1,2})[-/.](20\d{2})\b|\b(\d{1,2})(?:st|nd|rd|th)? (?:of )?(" + "|".join(MONTHS) + r"|" + "|".join(m[:3] for m in MONTHS) + r"),? (20\d{2})\b"
HOURS = r"\b([01]?\d|2[0-3])[:.]?([0-5]\d) ?(?:hours|hrs|hour|h)\b"
CLOCK = r"\b(\d{1,2})(?:[:.]([0-5]\d))? ?(am|pm|a\.m\.|p\.m\.)(?!\w)"
ROUTINE = r"\b(request(s|ed|ing)? (the |your )?(police|station|sho|good)|necessary action|take action|investigate the matter|registered (a|the) case|lodge\w* (a|this|the) (complaint|report)|hence this (complaint|report)|fictional|demonstration purposes)\b"
LEGAL = r"\bfrom a person other than a sleeping person\b"
PERSON = [
    r"\b(caste|religion|community|sub-?caste)\s*[:\-]\s*[^,.;\n]*[,;]?",
    r"\b[SWDCH]/[oO]\.?\s*(late\s*)?(sri|smt|mr|mrs)?\.?\s*([A-Z]\.\s*)*[A-Z][\w.]*(\s+[A-Z][\w.]*)*,?",
    r"\baged( about)?\s*\d{1,3}( years?| yrs?)?,?", r"\b(age)\s*[:\-]\s*\d{1,3}( years?)?,?", r"\b(occupation|occ)\s*[:\-]\s*[^,.;\n]*,?",
    r"\b(resident of|r/o\.?|residing at)\b.*?(?=,?\s*(reported|stated|complained|lodged|has|came|appeared|gave)\b|[;\n]|$)",
]
ROAD = r"\b(?:railway|rly|train|bus|market|temple|hospital|college|school|bank|farm|church|station|shop|stand|\s)+\s(road|street|lane|junction|gate|cross roads?)\b"
TO_POLICE = r"\b(inform\w*|report\w*|complain\w*|call\w*|went|came|approach\w*|rush\w*|dial\w*|contact\w*|told|gone|go)( it| this| the matter)?( to)? (the |your |our )?(nearest |local |near by |nearby )?police( station| control room)?\b|\bpolice station\b"


def _twelve(hour, minute="00"):
    h = int(hour)
    return f"{h % 12 or 12}:{minute or '00'} {'PM' if h >= 12 else 'AM'}"


def _times(text):
    """"16:30 hours" becomes "4:30 PM", so every part of the app understands it."""
    return re.sub(HOURS, lambda m: _twelve(m[1], m[2]), text, flags=re.I)


def public(text):
    """The complaint without caste or religion. Every page and report uses this, except the original text in the case file."""
    return re.sub(PERSON[0], "", text, flags=re.I)


def is_formal(text):
    return bool(re.search(HOURS + r"|\b[SWDCH]/[oO]\b|\bresident of\b|\br/o\b|\bcaste\s*:|\baged( about)? \d", text, re.I))


@lru_cache(maxsize=2000)
def story(text):
    """The complaint without routine lines and personal particulars. A short, simple complaint comes back almost unchanged."""
    text = _times(text)
    parts = re.split(r"([.;\n])", re.sub(LEGAL, " ", text, flags=re.I))  # piece by piece, so a very long text stays fast
    for i in range(0, len(parts), 2):
        if re.search(ROUTINE, parts[i], re.I): parts[i] = " "
        elif re.search(r"\breported (on|at) ", parts[i], re.I): parts[i] = re.split(r",? (?:and )?(?:was |were )?reported (?:on|at) ", parts[i], flags=re.I)[0]
    text = "".join(parts)
    for look in PERSON: text = re.sub(look, " ", text, flags=re.I)
    text = re.sub(TO_POLICE, " ", text, flags=re.I)
    text = re.sub(ROAD, r" \1", text, flags=re.I)  # "Railway Station Road" is a road, not a station
    if is_formal(text) or "\n" in text: text = re.sub(r"[ \t]*\n+[ \t]*", "\n", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def exact(words, original):
    """The longest part of these words that stands in the complaint exactly as written. story() leaves words out, so a quote is always checked here."""
    whole, words = " ".join(original.split()), words.split()
    for size in range(len(words), 2, -1):
        for start in range(len(words) - size + 1):
            part = " ".join(words[start:start + size])
            if part in whole: return part
    return ""


def _date(text):
    m = re.search(DATE, text, re.I)
    if not m: return ""
    if m[1]: d, mo, y = int(m[1]), int(m[2]), int(m[3])
    else: d, mo, y = int(m[4]), next(i for i, name in enumerate(MONTHS, 1) if name.startswith(m[5].lower()[:3])), int(m[6])
    return messy.real_date(f"{y}-{mo:02d}-{d:02d}")


def _clock(text):
    m = re.search(CLOCK, _times(text), re.I)
    return f"{int(m[1])}:{m[2] or '00'} {'PM' if m[3].lower().startswith('p') else 'AM'}" if m else ""


def _sentences(text):
    text = re.sub(r"\b(Smt|Sri|Mr|Mrs|Dr|No|St|Rs)\.\s*", r"\1 ", _times(text))
    text = re.sub(r"\b([A-Z])\.\s+(?=[A-Z])", r"\1 ", text)
    return [s.strip() for s in re.split(r"(?<=[.!?;])\s+(?=[A-Z\"])|\n+", text) if s.strip()]


HAPPENED = r"\b(snatch\w*|stole\w*|took|taken|pull\w*|grabb\w*|robb\w*|broke\w*|missing|gone|occurred|theft|not there|cut)\b"


def event(text):
    """{"date", "clock", "reported_date", "reported_clock"}. The header is trusted first, then the sentence about the theft."""
    whole = _times(text)
    said = re.search(r"\b(?:occurr?ed|happened|took place|incident)\b(.{0,60})", whole, re.I | re.S)
    first = re.split(r"\breported\b", said[1], flags=re.I)[0] if said else ""
    told = re.search(r"\breported (?:on|at)\b(.{0,45})", whole, re.I | re.S)
    lines = [s for s in _sentences(story(text)) if re.search(HAPPENED, s, re.I)]
    # "At 6 AM next morning it was not there" is when it was noticed, not when it was taken
    exact = [s for s in lines if not re.search(r"\b(next|following) (morning|day)\b|\bin the morning (we|i) (saw|found)\b|\b(not there|missing|gone)\b.{0,20}\bwhen (i|we|he|she) (came|returned|got|went) back\b|\bnoticed\b", s, re.I)]
    from_line = lambda get: next((v for v in map(get, exact if get is _clock else lines) if v), "")
    dates = [d for d in (_date(s) for s in _sentences(text)) if d]
    return {"date": _date(first) or from_line(_date) or (dates[0] if dates else ""), "clock": _clock(first) or from_line(_clock),
            "reported_date": _date(told[1]) if told else "", "reported_clock": _clock(told[1]) if told else "",
            "noticed": bool(len(exact) < len(lines) and not _clock(first))}


def timeline(text):
    """[{"clock", "date", "words"}] in time order: only what the complaint says."""
    text = public(text)
    for look in PERSON[1:]: text = re.sub(look, " ", text, flags=re.I)
    found, day = [], ""
    for s in _sentences(text):
        day = _date(s) or day
        if re.search(r"\boccurr?ed on\b", s, re.I):
            e = event(text)
            if e["reported_clock"]: found.append({"date": e["reported_date"] or day, "clock": e["reported_clock"], "words": "Reported to the police"})
            continue
        at = _clock(s)
        if at: found.append({"date": day, "clock": at, "words": s if len(s) < 230 else s[:225].rsplit(" ", 1)[0] + " ..."})
    def order(line):
        h, rest = line["clock"].split(":"); m, half = rest.split(" ")
        return line["date"], int(h) % 12 + (12 if half == "PM" else 0), int(m)
    return sorted(found, key=order)


COLOURS = r"black|white|red|blue|grey|gray|silver|green|yellow|orange|maroon|brown"
KINDS = [("Auto", r"\bauto(?:rickshaw| rickshaw)?\b"), ("Car", r"\b(car|jeep|suv|sedan)\b"), ("Van or lorry", r"\b(van|lorry|truck|tempo|goods carrier)\b"),
         ("Scooter", r"\b(scooter|scooty|activa|access|jupiter|dio)\b"), ("Motorcycle", r"\b(motor ?cycle|bike|pulsar|splendor|shine|bullet|\bfz\b|apache|two.?wheeler)\b")]
MANY = {"two": "2", "2": "2", "three": "3", "3": "3", "four": "4", "4": "4"}
PEOPLE = r"(?:unknown |unidentified |young |other )*(?:persons?|men|man|boys?|youths?|individuals?|people|offenders?|thie(?:f|ves)|ladies|lady|women|woman|strangers?|riders?|someone)"
NOT = r"\b(no|not|without|never|nobody|didn'?t|did not|don'?t|do not|could not|cannot)\b[^.,;]{0,25}$"


def _said(look, text):
    """The first place where it is said and not denied."""
    return next((m for m in re.finditer(look, text, re.I) if not re.search(NOT, text[:m.start()], re.I)), None)


def _around(text, m):
    from parts.clues import _words_around
    return _words_around(text, *m.span()) if m else ""


@lru_cache(maxsize=2000)
def _profile(text, theft_type):
    text = re.sub(r"\b(very few|few|no|some|many) (people|persons|passers.?by)\b[^.;]*", " ", story(text), flags=re.I)
    found = {}
    def put(name, value, m): found[name] = {"value": value, "words": _around(text, m)}
    many = _said(rf"\b(two|three|four|2|3|4) {PEOPLE}\b", text)
    one = _said(rf"\b(an?|one|the|single|unknown|unidentified) {PEOPLE}\b|\b(offender|pillion rider|thief|snatcher)\b|\b(he|she) (ran|came|escaped|fled|snatched|took|sped|rode|drove|walked away)\b", text)
    pair = _said(r"\b(two|both) (on|of them|came on) (a |the )?(bike|motorcycle|scooter)?|\bboth (wore|were|had|ran|escaped)\b|\b(rider and|with a) pillion\b", text)
    if many: put("count", MANY[many[1].lower()], many)
    elif pair: put("count", "2", pair)
    elif one: put("count", "1", one)
    covered = [(n, _said(rx, text)) for n, rx in (("Helmet", r"\bhelmets?\b"), ("Face mask", r"\b(mask(ed|s)?|kerchief|handkerchief|scarf|cloth) ?(on|over|around|covering)?( (his|her|their|the) face)?\b(?<!cloth)|\bface (was )?covered\b"))]
    covered = [(n, m) for n, m in covered if m]
    if covered: put("face", " and ".join(n.lower() if i else n for i, (n, _) in enumerate(covered)), covered[0][1])
    clothes = _said(rf"\b(wearing|wore|dressed in|in)( an?| the)? ((?:{COLOURS}|checked|striped|khaki|full.sleeved?|half.sleeved?|torn)[\w -]{{0,18}}(shirts?|t-?shirts?|jackets?|caps?|pants?|jeans|saree|kurta|hoodies?|uniforms?))\b|\b((?:{COLOURS}) (?:shirts?|t-?shirts?|jackets?|caps?|hoodies?))\b", text)
    if clothes: put("clothes", (clothes[3] or clothes[5]).lower(), clothes)
    looks = _said(r"\b(tall|short|thin|slim|fat|stout|well.built|beard(ed)?|moustache|tattoo|scar|limp\w*|curly hair|long hair|about \d\d years( old)?|aged about \d\d)\b", text)
    if looks: put("looks", looks[0].lower(), looks)
    used = [s for s in re.split(r"(?<=[.;!?\n])\s*", text) if not (theft_type in ("Two-wheeler theft", "Other motor vehicle theft") and re.search(r"\b(my|our|parked)\b", s, re.I) and not re.search(r"\b(another|other|their|his) (bike|vehicle|scooter|motorcycle|car)\b|\b(men|boys|persons|people|man|boy|person) (came )?(on|in) an? ", s, re.I))]
    for s in used:
        for name, rx in KINDS:
            m = _said(rx, s)
            if m and theft_type in ("Two-wheeler theft", "Other motor vehicle theft") and not re.search(rf"\b(came|escaped|fled|sped away|pushing|pushed|men|boys|persons|people|man|boy|person) (away |off )?(on|in|by|with) (a|an|another|their|his)\b[^.]{{0,20}}{re.escape(m[0])}|\banother [^.]{{0,14}}{re.escape(m[0])}", s, re.I): continue  # the stolen vehicle is not the thief's
            if m and re.search(r"\b(came|escaped|fled|left|rode|sped|drove|on|in|parked|riding|vehicle|went|ran)\b", s, re.I) and not re.search(rf"\b(my|our)\b[^.]{{0,14}}{re.escape(m[0])}", s, re.I) and not re.search(rf"\b(from|by|inside) (the|an|a) {re.escape(m[0])}\b", s, re.I):
                shade = re.search(rf"\b({COLOURS})\b[\w -]{{0,14}}{re.escape(m[0])}", s, re.I)
                found["vehicle"] = {"value": (shade[1].capitalize().replace("Gray", "Grey") + " " + name.lower()) if shade else name, "words": _around(s, m)}
                break
        if "vehicle" in found: break
        m = _said(r"\b(his|her|their|a|the) vehicle\b", s)
        if m and "vehicle_unclear" not in found: found["vehicle_unclear"] = {"value": "A vehicle, kind not stated", "words": _around(s, m)}
    way = _said(r"\b(towards|toward|in the direction of) (the )?(?!a nearby|her|him|me|us)([A-Z][\w]*(?: [A-Z][\w]*)*(?: (?:road|junction|side|station|street))?)", text)
    if way and re.search(r"\b(escaped|fled|ran|sped|went|left|rode|drove)\b", text[max(0, way.start() - 60):way.start()], re.I): put("direction", way[3], way)
    behind = _said(r"\bfrom behind\b|\bcame behind\b", text)
    if behind: put("approach", "From behind", behind)
    return found


def profile(case):
    """{"count", "face", "clothes", "looks", "vehicle", "direction", "approach"}: {"value", "words"}. The officer's answers win."""
    found = dict(_profile(case.get("fir_contents", ""), case.get("mo", {}).get("theft_type", "")))
    for name, answer in (case.get("answers") or {}).items():
        if name in ("count", "face", "clothes", "vehicle", "direction") and answer.get("state") == "Known" and answer.get("text"):
            seen = _profile(f"A man was there with {answer['text']}. He escaped on {answer['text']}.", "").get(name)
            number = re.search(r"\b(\d|two|three|four|one)\b", answer["text"], re.I)
            value = (MANY.get(number[1].lower(), "1") if number else "") if name == "count" else seen["value"] if seen and name in ("face", "vehicle") else answer["text"].strip().lower()
            if value: found[name] = {"value": value, "words": "Answer to a question"}
    if "vehicle" in found: found.pop("vehicle_unclear", None)
    return found


def sheet(case):
    """[{"group", "label", "value", "words"}]. value is "" when the complaint does not say it."""
    text, mo, when, who = case.get("fir_contents", ""), case["mo"], event(case.get("fir_contents", "")), profile(case)
    from parts import rules
    rows = []
    def row(group, label, value, words=""): rows.append({"group": group, "label": label, "value": value or "", "words": words or ""})
    def find(look, part=1):
        m = re.search(look, text)
        return " ".join(m[part].split()).strip(" ,.") if m else ""
    title = r"(?:Smt|Sri|Mr|Mrs|Ms|Kum|Dr)\.?\s+((?:[A-Z]\.\s*)*[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)"
    name = find(title + r"(?=,?\s*(?:[SWDCH]/[oO]|aged|age))") or find(r"\b[Mm]y name is ((?:[A-Z]\.?\s*)*[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)")
    row("Complainant", "Name", name)
    row("Complainant", "Age", find(r"\b[Aa]ged?(?: about)?\s*:?\s*(\d{1,3})\b"))
    row("Complainant", "Occupation", find(r"\b[Oo]cc(?:upation)?\s*[:\-]\s*([^,.;\n]+)"))
    row("Complainant", "Address", find(r"(?:resident of|[Rr]/[oO]\.?|residing at)\s+(.+?)(?=,?\s*(?:reported|stated|complained|lodged)\b|[;\n]|$)"))
    row("Incident", "Kind of theft", mo.get("theft_type"))
    row("Incident", "Date", messy.nice_date(mo.get("date") or when["date"]))
    row("Incident", "Time", mo.get("clock") or when["clock"] or (rules.pretty(mo["time_band"]) if mo.get("time_band") else ""))
    row("Incident", "Reported", " ".join(x for x in (messy.nice_date(when["reported_date"]), when["reported_clock"]) if x))
    place = find(r"(?:near|at)\s+((?:[A-Z][\w.]*\s?)+(?:,\s*(?:[A-Z][\w.]*\s?)+)*)(?=,?\s*(?:and|was|on|,|\.|$))")
    row("Incident", "Place", place or ", ".join(x for x in (rules.pretty(mo["place"]) if mo.get("place") else "", mo.get("area")) if x))
    row("Incident", "Method", rules.pretty(mo["method"]) if mo.get("method") else "")
    row("Property", "Property", mo.get("item"))
    row("Property", "Weight or size", find(r"((?:approximately |about )?\d+(?:\.\d+)?\s*(?:tolas?|grams?|gms?|kgs?|sovereigns?)\b)"))
    row("Property", "Value", find(r"((?:₹|Rs\.?|INR)\s?[\d,]+(?:\s?/-)?|\b[\d,]+\s*(?:rupees|lakhs?)\b)"))
    number = case.get("property_id_no")
    row("Property", "Serial or registration number", number)
    for key, label in (("count", "How many people"), ("face", "Face covered with"), ("clothes", "Clothes"), ("looks", "Build or marks"), ("approach", "Came"), ("vehicle", "Vehicle used"), ("direction", "Went towards")):
        got = who.get(key) or (who.get("vehicle_unclear") if key == "vehicle" else None)
        row("Person and escape", label, got and got["value"], got and got["words"])
    from parts.linker import hide_number
    row("Person and escape", "Vehicle number", hide_number(case["suspect_vehicle"]) if case.get("suspect_vehicle") else f"Part: {case['partial_vehicle']}" if case.get("partial_vehicle") else "")
    return rows
