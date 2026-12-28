"""MO Matcher engine: reads a complaint, pulls out MO fields, finds similar cases.
Runs offline with keyword rules. To use an AI model later, replace extract() and
return the same dictionary."""
import re
from math import radians, sin, cos, asin, sqrt

AREAS = {"Gajuwaka": (17.690, 83.210), "MVP Colony": (17.742, 83.337), "Dwaraka Nagar": (17.728, 83.308),
         "Madhurawada": (17.818, 83.353), "Seethammadhara": (17.742, 83.312), "NAD Junction": (17.742, 83.232),
         "Pendurthi": (17.830, 83.200), "Bheemili": (17.890, 83.452), "Akkayyapalem": (17.735, 83.298),
         "Gopalapatnam": (17.749, 83.217), "Rushikonda": (17.782, 83.385)}

# Checked in this order, first in the opening sentence, then in the whole complaint.
TYPES = [
    ("Temple theft", r"silver ornaments|brass lamp|hundi|idol"),
    ("Farm / site equipment theft", r"water motor|motor pump|copper wire|drilling machine|pump ?set"),
    ("Luggage theft", r"suitcase|handbag|laptop bag|luggage|backpack"),
    ("Shop theft", r"cash box|new phones|cartons|shutter|\bshop (was|lo)\b"),
    ("Chain snatching", r"gold chain|mangalsutra|\bchain\b"),
    ("House theft", r"bangles|necklace|television|silver items|laptop and cash|almirah|jewel"),
    ("Other motor vehicle theft", r"auto ?rickshaw|\bcar\b|goods van|\blorry\b"),
    ("Mobile phone theft", r"phone|mobile|handset|\bcell\b"),
    ("Two-wheeler theft", r"splendor|pulsar|activa|\bfz\b|access|shine|scoot|bike|motor ?cycle|two.?wheeler|bullet"),
]
PLACES = [
    ("hostel", r"hostel"), ("hospital", r"hospital|clinic"), ("train_station", r"railway|train|station entrance"),
    ("bus_stand", r"\bbus\b|rtc"), ("temple", r"temple|gudi"), ("beach_road", r"beach|seaside"),
    ("construction_site", r"construction|unfinished building|site store"), ("farm", r"farm|field|polam"),
    ("tea_shop", r"tea (shop|stall)|tiffin"), ("market", r"market|bazaar"), ("apartment", r"apartment|\bflat\b"),
    ("shop", r"\bshop\b|store"), ("house", r"house|residence|home|intlo"), ("street", r"street|road|lane"),
]
METHODS = {
    "lock_broken": r"(handle|steering).{0,12}lock", "key_left": r"key.{0,25}(ignition|still in|left|marchi)|(forgot|left).{0,15}key",
    "pushed_away": r"push(ed|ing).{0,40}(bike|scooter|away|engine)|two-wheeler pushing|nettuk", "fake_buyer": r"test (ride|drive)|trial ride|buyer took|konada",
    "bike_snatch": r"(grabbed|snatch|pulled away|laakk)", "pickpocket": r"pocket|jebu|from the bag|crowded bus",
    "charging": r"charg|plugged", "borrowed_call": r"(urgent|emergency|one) .{0,12}call|borrowed",
    "back_door": r"(back|rear|kitchen).{0,12}door|venuka thalupu", "open_window": r"window|kitiki",
    "fake_staff": r"meter|electricity (worker|staff)|gas agency", "front_lock_away": r"(front|main) door|out of town|from a trip|oorelli|mundu thalupu",
    "no_forced_entry": r"forced entry|no lock was|doors were intact|emi virigipoledu", "bike_pull": r"(neck|snatch|pulled|medalo)",
    "asked_address": r"address|directions", "on_foot": r"on foot|\bran (towards|to|into)\b|came running|walked (up|behind)", "fake_police": r"police|officer", "shutter": r"shutter",
    "distraction": r"distract|kept the owner busy|partner took|maatallo", "roof": r"roof|ceiling|pai kappu",
    "no_key": r"key was with|both keys|while locked|key naa daggare", "rented": r"\brent|hired|hire\b",
    "drink": r"drink|\btea and\b|offered tea|drowsy|ichina tea", "sleeping": r"asleep|dozed|sleeping|nidrapotun",
    "helper": r"offered to carry|porter|helped with|saayam", "unattended": r"unattended|left on a seat|left it behind|seat meeda",
    "gate_lock": r"gate|inner door|grill", "crowd": r"rush|crowd|queue|festival",
    "store_lock": r"(store|tool) ?room|shed", "loaded_van": r"\bvan\b|goods (vehicle|carrier)|tyre marks",
}
BY_TYPE = {
    "Two-wheeler theft": ["fake_buyer", "pushed_away", "lock_broken", "key_left"],
    "Mobile phone theft": ["borrowed_call", "charging", "bike_snatch", "pickpocket"],
    "House theft": ["fake_staff", "no_forced_entry", "back_door", "open_window", "front_lock_away"],
    "Chain snatching": ["fake_police", "asked_address", "bike_pull", "on_foot"],
    "Shop theft": ["roof", "distraction", "shutter"],
    "Other motor vehicle theft": ["drink", "rented", "no_key"],
    "Luggage theft": ["helper", "sleeping", "unattended"],
    "Temple theft": ["gate_lock", "crowd"],
    "Farm / site equipment theft": ["loaded_van", "store_lock"],
}
SEEN = [
    ("Two persons with helmets", r"helmet"), ("One person with face mask", r"mask"),
    ("Person with red cap", r"(red|erra).{0,12}cap"), ("Left in an auto", r"(in|into) an auto|autorickshaw was used|auto lo velli"),
]
LABEL = {
    "lock_broken": "Handle lock broken", "key_left": "Key left in vehicle", "pushed_away": "Pushed away by another vehicle",
    "fake_buyer": "Posed as buyer, test ride", "bike_snatch": "Snatched from a moving bike", "pickpocket": "Pickpocketed in a crowd",
    "charging": "Taken while charging", "borrowed_call": "Borrowed for an urgent call", "back_door": "Back door lock broken",
    "open_window": "Entry through window", "fake_staff": "Posed as meter staff", "front_lock_away": "Front lock broken, family away",
    "no_forced_entry": "No forced entry", "bike_pull": "Pulled from neck by bike riders", "asked_address": "Asked for an address", "on_foot": "Snatched by a person on foot",
    "fake_police": "Posed as police", "shutter": "Shop shutter forced", "distraction": "Staff distracted", "roof": "Entry through roof",
    "no_key": "Taken while locked", "rented": "Hired and not returned", "drink": "Driver made drowsy", "sleeping": "Taken while asleep",
    "helper": "Posed as a helper", "unattended": "Left unattended", "gate_lock": "Gate lock broken", "crowd": "Taken in a festival rush",
    "store_lock": "Store room lock broken", "loaded_van": "Loaded into a van"}
FIELDS = {"theft_type": "Theft type", "method": "Method", "place": "Place type", "time_band": "Time of day", "seen": "Person seen", "item": "Property"}
WEIGHTS = {"theft_type": 20, "method": 35, "place": 15, "time_band": 10, "seen": 10, "item": 5}
NEAR = 5  # points for a case within 5 km
ITEMS = ["black Splendor", "red Pulsar", "grey Activa", "blue FZ", "white Access", "black Shine", "Redmi phone", "Samsung Galaxy phone",
         "Realme phone", "Vivo phone", "OnePlus phone", "iPhone", "gold necklace", "gold bangles", "cash and silver items", "laptop and cash",
         "television", "gold chain", "mangalsutra", "cash box", "new phones", "cigarette cartons and cash", "white car", "auto rickshaw",
         "goods van", "laptop bag", "handbag", "travel suitcase", "silver ornaments", "brass lamps", "water motor", "copper wire bundle", "drilling machine"]


def pretty(v):
    return "Not found" if not v else LABEL.get(v, v.replace("_", " ").capitalize() if v.islower() else v)


def _first(rules, *texts):
    for t in texts:
        for name, rx in rules:
            if re.search(rx, t):
                return name
    return ""


def _time(t):
    m = re.search(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm)\b", t)
    if m:
        h = int(m[1]) % 12 + (12 if m[3] == "pm" else 0)
        return ("night" if h >= 21 or h < 3 else "early_morning" if h < 7 else "morning" if h < 12 else "afternoon" if h < 17 else "evening")
    return _first([("early_morning", r"early morning|dawn|thellavaru"), ("morning", r"morning|poddunna"), ("afternoon", r"afternoon|noon|madhyahnam"),
                   ("evening", r"evening|sayantram"), ("night", r"night|raatri|ratri")], t)


def extract(text):
    t = re.sub(r"\s+", " ", text.lower()).replace("’", "'")
    head = re.split(r"(?<=[a-z])\. ", t)[0]
    kind = _first(TYPES, head, t)
    return {"theft_type": kind,
            "method": _first([(m, METHODS[m]) for m in BY_TYPE.get(kind, [])], t),
            "place": _first(PLACES, head, t), "time_band": _time(t), "seen": _first(SEEN, t),
            "item": next((i for i in ITEMS if i.lower() in t), ""),
            "area": next((a for a in AREAS if a.lower() in t), "")}


def km(a, b):
    la1, lo1, la2, lo2 = map(radians, (*a, *b))
    return 12742 * asin(sqrt(sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2))


def compare(new, old, new_pos=None, old_pos=None, weights=None):
    """Score 0-100 plus the plain reasons. Missing fields never count as a match."""
    w = weights or WEIGHTS
    hit = [f for f in FIELDS if new.get(f) and new.get(f) == old.get(f)]
    score, why = sum(w[f] for f in hit), [f"Same {FIELDS[f].lower()}: {pretty(new[f])}" for f in hit]
    if new_pos and old_pos:
        d = km(new_pos, old_pos)
        if d <= 5:
            score += NEAR
            why.append(f"About {d:.1f} km apart")
    return round(100 * score / (sum(w.values()) + NEAR)), why, hit


def learned_weights(votes):
    """Officer votes nudge each field by up to 40% either way."""
    w = {}
    for f, base in WEIGHTS.items():
        s = sum((1 if v["vote"] == "Useful" else -1) for v in votes if f in str(v["fields"]).split("|"))
        w[f] = base * (1 + max(-.4, min(.4, s * .05)))
    return w


def next_steps(mo, matches):
    s = [f"Collect CCTV near the {pretty(mo['place']).lower() if mo['place'] else 'place of theft'} for the {pretty(mo['time_band']).lower() if mo['time_band'] else 'reported time'}, before it is overwritten."]
    k = mo["theft_type"]
    if k == "Mobile phone theft": s.append("Note the IMEI and ask the owner to block the phone through the CEIR portal.")
    if k in ("Two-wheeler theft", "Other motor vehicle theft"): s.append("Share the registration number for number plate camera alerts.")
    if k in ("House theft", "Shop theft", "Temple theft"): s.append("Protect the entry point and request a fingerprint team.")
    if mo["method"] in ("fake_buyer", "borrowed_call", "helper", "rented", "drink", "fake_staff", "fake_police", "asked_address"):
        s.append("Someone spoke to the person. Record a description, language and exact words used.")
    if matches: s.append("Compare the evidence with " + ", ".join(matches) + ".")
    miss = [FIELDS[f].lower() for f in FIELDS if not mo[f]]
    if miss: s.append("Ask the complainant about: " + ", ".join(miss) + ".")
    return s
