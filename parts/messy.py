"""MEMBER 1: helpers for messy complaints. They work offline and need no AI.

fix_spelling()  "hospitel" becomes "hospital"
drop_denied()   removes "nobody stole my phone", so the phone is not read as stolen
theft_part()    removes "I went to the market", so the market is not read as the place of theft
read_more()     extra patterns, used only when the main rules find nothing
summarise()     a few short sentences made only from the details we found, so it cannot invent facts
missing()       the details that the officer should still ask
"""
import difflib
import re
from datetime import date

from parts import rules

WORDS = """activa splendor pulsar scooter motorcycle bicycle vehicle handle steering ignition charging hospital hostel market
apartment helmet temple railway station window kitchen shutter jewellery bangles necklace mangalsutra television mobile phone
electricity police officer address directions morning afternoon evening night suitcase luggage handbag construction
snatched pushed broken unattended customer office""".split() + [w.lower() for a in rules.AREAS for w in a.split() if len(w) > 4]
SHORT = {"hndle": "handle", "morng": "morning", "mrng": "morning", "eveng": "evening", "nite": "night", "nyt": "night", "nyte": "night", "evng": "evening", "aftn": "afternoon", "mobl": "mobile",
         "mbl": "mobile", "fone": "phone", "phn": "phone", "bik": "bike", "byke": "bike", "hosptl": "hospital", "polce": "police",
         "chian": "chain", "bangels": "bangles", "bangls": "bangles", "chan": "chain", "chn": "chain", "gld": "gold", "hous": "house", "hse": "house", "frnt": "front", "bak": "back", "lok": "lock", "dor": "door", "brokn": "broken",
         "brken": "broken", "wen": "when", "gon": "gone", "vilage": "village", "helmt": "helmet", "persns": "persons", "peple": "people", "ppl": "people", "bustand": "bus stand",
         "lapto": "laptop", "stesn": "station", "stn": "station", "electrcty": "electricity", "trail": "trial", "poyndi": "poyindi", "mobil": "mobile", "shp": "shop", "camra": "camera",
         "nagr": "nagar", "colny": "colony", "dwarka": "dwaraka"}


def fix_spelling(text):
    """Correct only words that are very close to a word we need. Everything else stays the same."""
    def fix(match):
        word = match[0]
        low = word.lower()
        if low in SHORT: return SHORT[low]
        if len(low) < 5 or low in WORDS or low.rstrip("s") in WORDS: return word
        near = difflib.get_close_matches(low, WORDS, 1, 0.86)
        return near[0] if near and near[0][0] == low[0] else word
    return re.sub(r"[A-Za-z]+", fix, text)


def drop_denied(text):
    """ "Nobody stole my phone but my scooter was taken" becomes "but my scooter was taken"."""
    return re.sub(r"\b(nobody|no ?one|none) (has |had )?(stole|stolen|took|taken|robbed)\b.*?(?=\bbut\b|[.,;]|$)", " ", text, flags=re.I | re.S)


THEFT_WORDS = r"\b(stole|stolen|theft|robbed|snatched|took|taken|missing|broke|broken|dongat\w*|teesuk\w*)\b"
AT_HOME = r"\b(house|home|flat|apartment|almirah|locker|intlo|inti|illu)\b"
SNATCHED = r"snatch|pull|neck|\btore\b|grab|\blaa?g|address|police|walking|wearing|medalo"


def fix_type(text, details):
    """Mistakes of the main rules: the thief's bike is not the stolen thing, a chain kept at home is not chain snatching,
    and "not stolen" is not a theft."""
    low = text.lower()
    if details["theft_type"] == "Two-wheeler theft" and re.search(r"chain|mangalsutra|necklace", low) and re.search(SNATCHED, low):
        details.update(theft_type="Chain snatching", method=details["method"] if details["method"] in rules.BY_TYPE["Chain snatching"] else "")
        details = read_more(text, details)
    if details["theft_type"] == "Mobile phone theft" and re.search(r"\b(entered|came (to|into)|from|in) (my|our) (mobile|cell|phone)s? (phone )?(shop|store)\b", low):
        details.update(theft_type="Shop theft", method="")
        details = read_more(text, details)
    if details["theft_type"] == "Chain snatching" and re.search(AT_HOME, low) and not re.search(SNATCHED, low):
        again = rules.extract(re.sub(r"gold chain|mangalsutra|chain", "jewel", low))
        details.update(theft_type=again["theft_type"], method=again["method"])
    said_no = r"\b(not|never) (been )?(stolen|a theft)\b"
    if re.search(said_no, low) and not re.search(THEFT_WORDS, re.sub(said_no, " ", low)):
        details.update(theft_type="", method="", item="")
    return details


# Places the person only visited, travelled from or lives in
VISITED = (r"\b(went|going|gone|go|came|coming|come|returned|returning|return|walked) (back )?(home )?(to|from) (the |a |my |our )?(\w+ )?{0}"
           r"|\b(live|lives|living|stay|staying|native|resident) (in|at|of|near) (the |a )?{0}"
           r"|{0} (ki|ku) (vell|poy)\w*")


def theft_part(text, names):
    """The complaint without places that were only visited. names is a pattern of place words."""
    return re.sub(VISITED.format("(" + names + ")"), " ", text, flags=re.I)


def better_place(text, details):
    """If another place is left after removing visited places, that one is where the theft happened."""
    for field, names in (("place", "|".join(rx for _, rx in rules.PLACES)), ("area", "|".join(rules.AREAS))):
        rest = theft_part(text, names)
        if rest != text:
            details[field] = rules.extract(rest)[field] or details[field]
    return details


MORE_TYPES = [
    ("Luggage theft", r"\b(my|naa) bag\b|^bag\b|\bbag (was|is|gone|missing|poyindi)|rucksack"),
    ("House theft", r"(house|home).{0,60}(gone|missing|stolen|broken)|jewel|\btv\b|(electricity|gas|meter).{0,60}(intiki|house|home)"),
    ("Two-wheeler theft", r"two.?wheeler|\bgaadi\b|\bbandi\b"),
    ("House theft", r"\b(inti|intlo|illu|thalupu)\b.{0,80}(pagal|poyi|teesuk|dongat)"),
    ("Other motor vehicle theft", r"\b(my|our) (auto|cab|taxi|van|lorry)\b.{0,40}(gone|missing|stolen|not there)"),
    ("Shop theft", r"\b(my|our) (\w+ )?(shop|store|showroom)\b.{0,200}\b(cash|money|goods|stock)\b"),
    ("House theft", r"\b(bedroom|kitchen|almirah|cupboard)\b.{0,120}\b(took|take|taken|gone|missing|stolen)\b"),
    ("House theft", r"\b(main|front|back) door\b.{0,120}\b(gold|silver|cash|money|jewel\w*)\b.{0,30}\b(gone|missing|stolen|taken)\b"),
]
MORE_METHODS = {
    "lock_broken": r"lock.{0,30}(broke|broken|cut|damaged|forced)|(broke|cut|forced).{0,20}lock|(lock|thaalam|taalam).{0,20}(virig|pagal|pagil)",
    "key_left": r"key.{0,25}(in|on|with) (it|the (bike|vehicle|scooter))|key.{0,15}forgot|(thaalam|key).{0,15}ke undi",
    "fake_buyer": r"(olx|sale|buy|purchase|sell|\bkon(ta|adani|tanani)).{0,80}(spin|ride|trial|drive|round|return)|(spin|trial|ride).{0,60}(return|came back)",
    "pushed_away": r"(push|pull|tow|dragg).{0,30}(another|other|second) (bike|scooter|vehicle)",
    "bike_snatch": r"(bike|motorcycle|scooter|riders?).{0,60}(took|pulled|grabbed|snatched|tore).{0,30}(phone|mobile|hand)",
    "pickpocket": r"(pocket|purse|crowd|rush).{0,60}(missing|gone|taken|removed)",
    "borrowed_call": r"(phone|call|talk to|speak to|ring) (his|her|to his|to her|home).{0,60}(ran|fled|gone|escap)|to make a call",
    "charging": r"(kept|put|left).{0,15}(for|on|to) charg",
    "front_lock_away": r"(went|gone|travel|out of (station|town)|returned|came back).{0,120}lock.{0,40}(broke|broken|cut|open)|front (door )?lock.{0,20}(broke|broken|cut).{0,60}(went|village|town|trip)|not (at|in) home.{0,60}lock",
    "back_door": r"(back|rear|kitchen).{0,15}(side )?door|venuka.{0,10}thalupu",
    "fake_staff": r"(said|told|claimed|came as|posing).{0,50}(current|electric|gas|water|cable|bank|municipal).{0,25}(office|staff|people|worker|man|men|connection)|(current|electricity|gas|water|cable|meter) (office|staff|people|men|vallu).{0,20}\b(ani|antu)\b",
    "bike_pull": r"(bike|motorcycle|scooter|riders?).{0,60}(tore|pull|took|snatch|grab).{0,30}(chain|neck|mangalsutra)|from my neck|\blaa?g(e|in|a)",
    "asked_address": r"(asked|asking).{0,25}(way|route|where)",
    "fake_police": r"(said|told|claimed).{0,20}(police|cid|inspector)",
    "roof": r"roof|asbestos|sheet above|from the top|ceiling",
    "distraction": r"(one|two|other).{0,40}(talk|busy|asking|showing).{0,80}(took|taken|missing)",
    "shutter": r"shutter",
    "drink": r"(drink|tea|juice|biscuit|food).{0,60}(faint|sleep|slept|uncons|drows)",
    "rented": r"(rent|hire|self.?drive).{0,80}(not return|never return|did not|didn't|switched off)",
    "sleeping": r"(slept|sleep|asleep|dozed|woke|nidra)",
    "helper": r"(help|carry|hold).{0,30}(bag|luggage|suitcase)",
    "unattended": r"(kept|left).{0,40}(bag|suitcase|luggage|it).{0,60}(minute|water|washroom|toilet|ticket)",
    "gate_lock": r"(gate|grill|door).{0,20}(broke|broken|cut|open)",
    "crowd": r"rush|crowd|festival|queue",
    "loaded_van": r"(van|truck|lorry|tempo|auto trolley|goods vehicle)",
    "store_lock": r"(shed|room|store|godown).{0,30}(broke|broken|cut|open)",
    "no_forced_entry": r"no (lock|door).{0,20}(broken|damage)|nothing (was )?broken",
    "open_window": r"window|kitiki",
}
# Other ways people say it. Used only when both lists above find nothing, so they cannot change an answer that was already found.
AWAY = r"\b(wedding|marriage|function|native|village|holiday|trip|temple tour|relatives|out of town|oorelli\w*|oori\w*)\b"
LAST_METHODS = {
    "key_left": r"(leaving|left|kept) .{0,20}\b(running|engine on|started)\b|(did not|didn'?t|forgot to) (take|remove).{0,12}keys?|(key|thaalam|taalam|thalam).{0,20}marchi",
    "pushed_away": r"push(ed|ing)?\b.{0,30}\b(leg|foot)\b|(another|other) (bike|scooter|vehicle).{0,40}push",
    "fake_buyer": r"\b(sale|sell|selling|olx|online|buyer|second.?hand)\b.{0,160}\b(never|not|didn'?t|did not|has not)\b.{0,12}\b(come|came|return\w*|back)\b|\btest\b.{0,60}(raledu|teesuk\w+)|\bbuyer\b.{0,100}\b(rode|drove|went) (away|off)",
    "bike_snatch": r"\b(bike|motorcycle|scooter|pillion|rider)\b.{0,80}\b(pluck\w*|grabb?\w*|took|snatch\w*|pull\w*)\b",
    "charging": r"plug ?point|\bsocket\b|\bcharger\b",
    "borrowed_call": r"\b(has|had|have|needs?|needed|wants?|wanted) to (ring|call|phone|contact|speak|talk)\b|\basked for my (phone|mobile)\b",
    "fake_police": r"\bkhaki\b|crime branch|constable|(keep|remove|put) (your|the|my|her) (gold )?chain.{0,30}(cover|packet|paper|bag|safe)",
    "asked_address": r"(wanted to know|show\w* me).{0,30}(where|address)",
    "front_lock_away": rf"(?=.*{AWAY})(?=.*(lock|door|thalupu|taalam|thaalam).{{0,40}}(open|cut|broke|pagal|virig))",
    "back_door": r"\b(kitchen|rear|back)\b.{0,12}\b(entrance|entry)\b|entrance at the back",
    "open_window": r"\bgrill\b.{0,20}\b(bent|cut|removed|broken)\b",
    "no_forced_entry": r"\bno (damage|sign|mark)s?\b.{0,25}\b(doors?|locks?)\b|\b(doors?|locks?) (are|were|is|was) (all )?(fine|ok|okay|intact|not broken)\b",
    "distraction": r"\bone (talked|spoke|asked|was talking)\b.{0,60}\b(other|another)\b|\b(one|two|three|some) of them\b.{0,60}\b(ask\w*|show\w*|talk\w*|bargain\w*)\b",
    "rented": r"\b(book|booked|rent|rented|hire|hired)\b.{0,120}(phone is off|switched off|(not|never|has not|did not).{0,12}(back|return))",
    "drink": r"\b(juice|drink|tea|coffee|biscuits?|sweets?|food)\b.{0,80}(not remember|n'?t remember|uncons\w*|faint\w*|dizzy|giddy)",
    "no_key": r"\b(both|all) (the |of the )?keys\b|\bkey is (at|with|in my)\b|\bhave the keys?\b|parked and locked",
    "helper": r"\b(will|offered to|said he).{0,20}\b(put|carry|lift|load|keep|hold)\b.{0,10}\b(luggage|bag|suitcase)\b",
}


MORE_TIMES = [
    ("early_morning", r"sunrise|before dawn"), ("morning", r"breakfast|udayam"), ("afternoon", r"\blunch\b|madhyanam"),
    ("evening", r"sunset|dusk"), ("night", r"\bdinner\b|bedtime"),
]
# Said without a colour or brand. We keep the plain word and do not add "gold" ourselves.
PLAIN_ITEMS = r"\b(bangles|necklace|earrings|ring|cash|laptop|silver|watch|bangaram)\b"
BIKE = r"pulsar|splendor|activa|apache|scooty|bike|motor ?cycle|scooter|two.?wheeler|rider|helmet|\bbandi\b|\bgaadi\b"


def read_more(text, details):
    """Fill only the blanks. The main rules always win."""
    details = dict(details)
    low = re.sub(r"\s+", " ", text.lower())
    if not details["theft_type"]:
        details["theft_type"] = next((name for name, rx in MORE_TYPES if re.search(rx, low)), "")
    if details["theft_type"] and not details["method"]:
        details["method"] = next((m for m in rules.BY_TYPE[details["theft_type"]] if re.search(MORE_METHODS.get(m, r"(?!)"), low)), "")
    if details["theft_type"] and not details["method"]:
        details["method"] = next((m for m in rules.BY_TYPE[details["theft_type"]] if re.search(LAST_METHODS.get(m, r"(?!)"), low)), "")
    if details["method"] == "bike_pull" and not re.search(BIKE, low):
        details["method"] = ""  # the label says "bike riders", so a bike must be mentioned
    if not details["place"] and re.search(r"\b(inti|intiki|illu)\b", low):
        details["place"] = "house"
    if not details["time_band"]:
        details["time_band"] = next((name for name, rx in MORE_TIMES if re.search(rx, low)), "")
    if not details["item"] and details["theft_type"] in ("House theft", "Shop theft", "Luggage theft"):
        found = re.search(PLAIN_ITEMS, low)
        details["item"] = found[1].replace("bangaram", "gold") if found else ""
    return details


# Missing is not the same as stolen. These words decide how sure the complaint is.
TAKEN = (r"\b(stole|stolen|theft|thie(f|ves)|robb\w*|snatch\w*|grabb\w*|pluck\w*|pull\w*|tore|broke|broken|(lock|door|grill|gate|shutter)( \w+){0,2} cut|forced|ran (away|off)|escaped|fled"
         r"|(some ?(one|body)|they|a (man|boy|lady|woman|person)|two (men|boys|persons|people)) (\w+ )?(took|removed|cut)|dongat\w*|teesuk\w*|teese\w*|pagal\w*|virig\w*)\b")
DOUBT = r"\b(do not|don'?t|not|no idea) (know|sure|remember)? ?(if|whether|where|how|who)\b[^.;!?]*"
UNSURE = {
    "lost": r"\b(lost|dropped|fallen|slipped)\b|\bfell (?!asleep|sick|ill)",
    "misplaced": r"\b(misplaced|kept it somewhere|forgot where|where i (kept|put|left)|cannot find|can'?t find|unable to find)\b",
    "given": r"\b(my|our) (elder |younger )?(brother|sister|son|daughter|husband|wife|father|mother|cousin|friend|uncle|aunt|roommate|nephew|niece|relative)\b[^.;]{0,30}\b(took|borrowed|has taken|has borrowed|gave|given)\b(?! (me |him |her |them )?(some |a |an )?(tea|coffee|juice|drink|water|food|biscuits?|sweets?|prasad\w*))",
    "record": r"\b(stock|inventory|register|records?|ledger|accounts?) (list|book|count|sheet|may be|is wrong)\b|\bnot in (the |our )?(stock|register|list)\b",
}


def how_sure(text, details):
    """Is a theft established? Returns (doubt, reasons). doubt is "" when the words or the method show that someone took it,
    "unsure" when the person gives another possible reason, and "missing" when the property is only said to be missing."""
    low = " ".join(text.lower().split())
    reasons = [name for name, rx in UNSURE.items() if re.search(rx, low)]
    if re.search(TAKEN, re.sub(DOUBT, " ", low)): return "", []
    if reasons: return "unsure", reasons
    if details.get("theft_type") and not details.get("method") and re.search(r"\b(missing|gone|not there|cannot be found|poyindi|ledu)\b", low): return "missing", []
    return "", []


def real_date(text):
    """A day like 2026-12-20, or blank if it is not a real day or is in the future."""
    try:
        return text if date.fromisoformat(text) <= date.today() else ""
    except (TypeError, ValueError):
        return ""


def day_name(text):
    """2026-12-25 becomes "Friday", or blank."""
    return date.fromisoformat(text).strftime("%A") if text else ""


def nice_date(text):
    return date.fromisoformat(text).strftime("%d %b %Y") if text else ""


# Words for the summary. Every sentence comes from a detail we found, so nothing is invented.
HAPPENED = {
    "Two-wheeler theft": "A two-wheeler was stolen", "Mobile phone theft": "A mobile phone was stolen", "House theft": "There was a house theft",
    "Chain snatching": "A chain was snatched", "Shop theft": "There was a shop theft", "Other motor vehicle theft": "A vehicle was stolen",
    "Luggage theft": "Luggage was stolen", "Temple theft": "There was a temple theft", "Farm / site equipment theft": "Farm or site equipment was stolen"}
PLACE_SAID = {"hostel": "at a hostel", "hospital": "at a hospital", "train_station": "at a railway station", "bus_stand": "at a bus stand", "temple": "at a temple",
              "beach_road": "on the beach road", "construction_site": "at a construction site", "farm": "on a farm", "tea_shop": "at a tea shop",
              "market": "in a market", "apartment": "in an apartment", "shop": "at a shop", "house": "at a house", "street": "on a street"}
TIME_SAID = {"early_morning": "early in the morning", "morning": "in the morning", "afternoon": "in the afternoon", "evening": "in the evening", "night": "at night"}
METHOD_SAID = {
    "on_foot": "A person on foot pulled it and ran",
    "lock_broken": "The handle lock was broken", "key_left": "The key was left in the vehicle", "pushed_away": "It was pushed away using another vehicle",
    "fake_buyer": "The person posed as a buyer and took a test ride", "bike_snatch": "It was snatched from a moving bike", "pickpocket": "It was picked from a pocket or bag",
    "charging": "It was taken while charging", "borrowed_call": "The person borrowed the phone for a call and left with it", "back_door": "They entered through the back door",
    "open_window": "They entered through a window", "fake_staff": "They posed as service staff to get in", "front_lock_away": "The front lock was broken while the family was away",
    "no_forced_entry": "No lock or door was broken", "bike_pull": "Bike riders pulled it from the neck", "asked_address": "The person first asked for an address",
    "fake_police": "They posed as police", "shutter": "The shop shutter was forced", "distraction": "The staff were distracted", "roof": "They entered through the roof",
    "no_key": "The vehicle was locked when it was taken", "rented": "It was hired and not returned", "drink": "The driver was made drowsy with food or drink",
    "sleeping": "It was taken while the owner was asleep", "helper": "The person offered to help and took it", "unattended": "It was left unattended",
    "gate_lock": "The gate lock was broken", "crowd": "It happened in a crowd", "store_lock": "The store room lock was broken", "loaded_van": "It was loaded into a van"}
SEEN_SAID = {"Two persons with helmets": "Two persons with helmets were seen", "One person with face mask": "One person with a face mask was seen",
             "Person with red cap": "A person with a red cap was seen", "Left in an auto": "They left in an auto"}


def clock(text):
    """The exact time if it was said, like "2:30 PM"."""
    found = re.search(r"\b(\d{1,2}(?:[:.]\d{2})?)\s*(am|pm)\b", text, re.I)
    return f"{found[1].replace('.', ':')} {found[2].upper()}" if found else ""


def summarise(d):
    """What happened, in short sentences: "A two-wheeler was stolen at a hospital in Gajuwaka, in the morning. The handle lock was broken." """
    if not d.get("doubt") and not any(d.get(f) for f in [*rules.FIELDS, "area"]):
        return "The details are not clear yet."
    line = "Property is missing" if d.get("doubt") else HAPPENED.get(d["theft_type"], "Something happened")
    if d["place"] and not (d["place"] in ("house", "shop", "temple") and "theft" in line and d["place"] in line):
        line += " " + PLACE_SAID[d["place"]]
    if d["area"]: line += " in " + d["area"]
    exact = d.get("clock", "")
    if exact and rules._time(exact.lower()) == d["time_band"]: line += ", at about " + exact
    elif d["time_band"]: line += ", " + TIME_SAID[d["time_band"]]
    if d.get("date"): line += ", on " + nice_date(d["date"])
    unclear = (d.get("doubt") or not d["theft_type"]) and "It is not clear yet if this is a theft"
    parts = [line, unclear, METHOD_SAID.get(d["method"]), d["item"] and ("Missing: " if d.get("doubt") else "Property taken: ") + d["item"], SEEN_SAID.get(d["seen"])]
    return ". ".join(p for p in parts if p) + "."


BLAME = r"\b(guilty|culprit|suspect|gang|arrest\w*|criminal|murder\w*|kill\w*|weapon|knife|gun)\b"


def safe_story(story, text):
    """Check an AI summary against the complaint. If anything looks added, return "" and the normal summary is used.
    It checks numbers, areas, names, places and blame words. It cannot catch every mistake, so the screen asks the officer to check."""
    if not isinstance(story, str): return ""
    story = " ".join(story.split())
    if not 20 <= len(story) <= 500: return ""
    said, told = fix_spelling(text).lower(), story.lower()
    words = set(re.findall(r"[a-z]+", said + " " + text.lower()))
    if set(re.findall(r"\d+", told)) - set(re.findall(r"\d+", text)): return ""
    if any(a.lower() in told and a.lower() not in said for a in rules.AREAS): return ""
    if set(re.findall(BLAME, told)) - words: return ""
    if any(re.search(rx, told) and not re.search(rx, said) for name, rx in rules.PLACES if name not in ("house", "street")): return ""
    # A capital letter inside a sentence is usually a name, so the complaint must have it too
    names = re.findall(r"(?<![.!?] )(?<!^)\b[A-Z][a-z]+", story)
    if any(n.lower() not in words for n in names if n not in ("AM", "PM", "Telugu", "English")): return ""
    return story


STATES = "AP|TS|TG|TN|KA|KL|MH|OD|OR|CG|GJ|DL|UP|MP|WB|HR|PB|RJ|BR|JH|GA"


def find_numbers(text):
    """Vehicle, phone and UPI numbers written in the complaint: [(field, number)].
    We cannot know whose number it is, so the app asks the officer and never links it by itself."""
    sep = r"[ .\-/]?"
    plates = re.findall(rf"\b((?:{STATES}){sep}\d{{1,2}}{sep}[A-Z]{{1,3}}{sep}\d{{4}})\b", text.upper())
    phones = re.findall(r"(?<!\d)(?:\+?91[ \-]?|0)?([6-9]\d{4}[ \-]?\d{5})(?!\d)", text)
    upi = re.findall(r"\b[\w.\-]{2,}@[a-z]{2,}\b(?!\.)", text, re.I)
    tidy = lambda x: re.sub(r"[ .\-/]", "", x)
    found = [("suspect_vehicle", tidy(p)) for p in plates] + [("suspect_phone", tidy(p)) for p in phones] + [("suspect_account", u.lower()) for u in upi]
    rest = text
    for p in plates: rest = re.sub(re.escape(p), " ", rest, flags=re.I)
    return list(dict.fromkeys(found + [("suspect_vehicle", p) for p in find_parts(rest)]))


FULL_PLATE = r"[A-Z]{2}[0-9]{1,2}[A-Z]{1,3}[0-9O]{4}"


def find_parts(text):
    """Half remembered vehicle numbers, such as "AP 711B" or "last 4 digits 7788"."""
    found = []
    begin = rf"\b((?:{STATES})[ \-]?\d[\dA-Z]{{0,4}}(?:[ \-](?!\d{{1,2}} ?[AP]M\b)(?=[A-Z]{{0,2}}\d)[A-Z0-9]{{1,6}})?)\b"
    for m in re.finditer(begin, text, re.I):
        if m[1][:2].upper() in ("OR", "UP", "GA", "MP") and not m[1][:2].isupper(): continue  # "or 2 men" is not a number
        found.append(m[1].upper())
    end = r"(?:last (?:3|4|three|four)? ?(?:digits?|numbers?)|ending(?: in| with)?|number ?plate|(?:bike|car|vehicle|auto|scooter|van) (?:number|no\.?))\W{0,3}(?:was |is |are |had )?(\d{3,4})\b"
    found += [m[1] for m in re.finditer(end, text, re.I)]
    return [p for p in dict.fromkeys(found) if not re.search(FULL_PLATE, re.sub(r"[^A-Z0-9]", "", p))]


def split_vehicle(typed):
    """What the officer typed: (full number, part of a number). Words like "not known" give two blanks."""
    tidy = re.sub(r"[^A-Z0-9]", "", str(typed or "").upper())
    if not re.search(r"\d", tidy): return "", ""
    if re.search(FULL_PLATE, tidy) or len(tidy) > 7: return " ".join(str(typed).split()), ""
    return "", tidy if len(tidy) >= 3 else ""


def missing(d):
    """Details the officer should still ask, in a natural order."""
    return [f for f in ("theft_type", "method", "item", "place", "area", "time_band", "date", "seen") if not d.get(f)]


def organise(d):
    """Arrange the details in the order an officer asks: [(question, answer)]. A blank answer means "ask this"."""
    say = lambda f: rules.pretty(d[f]) if d.get(f) else ""
    where = ", ".join(x for x in (say("place"), d.get("area", "")) if x)
    return [["What happened", "Property missing, theft not established" if d.get("doubt") else say("theft_type")], ["What is missing" if d.get("doubt") else "What was taken", say("item")], ["How", say("method")],
            ["Where", where], ["When", ", ".join(x for x in (say("time_band"), nice_date(d.get("date"))) if x)], ["Who was seen", say("seen")]]
