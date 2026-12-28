"""Counts for the Overview screen. It only counts, it does not judge or predict."""
from collections import Counter
from datetime import date

from parts.rules import pretty

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
TIMES = {"early_morning": "3 to 7 AM", "morning": "7 AM to 12", "afternoon": "12 to 5 PM", "evening": "5 to 9 PM", "night": "9 PM to 3 AM"}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def top(cases, field, size=6):
    """The most common values, as (name, count, bar length in percent)."""
    found = Counter(c["mo"].get(field) for c in cases if c["mo"].get(field)).most_common(size)
    return [(pretty(name), n, round(100 * n / found[0][1])) for name, n in found]


def with_day(case):
    """Sample cases have a day already. Cases entered here have it only if the officer gave the date of theft."""
    if case.get("occurrence_day"): return case
    day = case.get("theft_date")
    return {**case, "date_from": day, "occurrence_day": DAYS[date.fromisoformat(day).weekday()]} if day else None


def strength(n, most):
    """Colour strength in percent. It jumps over 50 to 70, where no text colour is easy to read."""
    part = n / most
    return round(part * 90) if part <= .55 else round(70 + (part - .55) * 66)


def summary(cases, theft_type=""):
    kinds = sorted({c["mo"]["theft_type"] for c in cases if c["mo"].get("theft_type")})
    if theft_type in kinds:
        cases = [c for c in cases if c["mo"].get("theft_type") == theft_type]
    else:
        theft_type = ""
    # Only cases with a known day of theft go in the date charts
    dated = [c for c in map(with_day, cases) if c]
    spots = Counter((c["mo"].get("time_band"), c["occurrence_day"]) for c in dated if c["mo"].get("time_band"))
    most = max(spots.values(), default=1)
    months = Counter(c["date_from"][:7] for c in dated)
    tallest = max(months.values(), default=1)
    busiest = max(spots, key=spots.get) if spots else None
    return {
        "entered": sum("made_by" in c for c in cases), "kinds": kinds, "chosen": theft_type, "total": len(cases), "undated": len(cases) - len(dated),
        "no_time": len(dated) - sum(spots.values()),
        "heat": [(pretty(t), hours, [(day, spots[t, day], strength(spots[t, day], most)) for day in DAYS]) for t, hours in TIMES.items()],
        "busiest": busiest and (busiest[1], pretty(busiest[0]), spots[busiest]),
        "months": [(MONTHS[int(m[5:]) - 1] + " " + m[:4], n, round(100 * n / tallest)) for m, n in sorted(months.items())],
        "areas": top(cases, "area"), "methods": top(cases, "method"), "types": top(cases, "theft_type"), "days": DAYS,
    }
