"""MEMBER 2: MATCHER. Scores old cases, gives one lead level and keeps the watch list."""
import json
import sqlite3
from contextlib import closing

from parts import rules

STRONG, WEAK = 85, 50


def find_matches(mo, cases, limit=5):
    """Return the best old cases: [{"case", "score", "reasons"}], highest score first.
    With the same score, the newest case comes first."""
    position = rules.AREAS.get(mo.get("area"))
    found = []
    for case in cases:
        score, reasons, _ = rules.compare(mo, case["mo"], position, (case["latitude"], case["longitude"]))
        found.append({"case": case, "score": score, "reasons": reasons})
    found.sort(key=lambda m: m["case"].get("date_from", ""), reverse=True)
    return sorted(found, key=lambda m: -m["score"])[:limit]


def lead_level(best_score, has_link):
    """One lead level from the best score and whether a detail such as a vehicle is shared."""
    if best_score >= STRONG and has_link:
        return "Strong lead"
    if best_score >= STRONG or has_link:
        return "Medium lead"
    if best_score >= WEAK:
        return "Weak lead"
    return "New method"


def _watch_table(db_path):
    db = sqlite3.connect(db_path, timeout=10)
    db.execute("create table if not exists watch(case_id text primary key, mo text)")
    return db


def save_to_watch_list(db_path, case_id, mo):
    """Save the case number and the six details only. This table is not encrypted."""
    details = {field: mo.get(field, "") for field in rules.FIELDS}
    if details.get("item") not in rules.ITEMS:
        details["item"] = ""  # an officer can type anything here, so it may hold private words
    with closing(_watch_table(db_path)) as db, db:
        db.execute("insert or replace into watch(case_id, mo) values(?, ?)", (case_id, json.dumps(details)))


def check_watch_list(db_path, mo):
    """Return the ids of saved cases that score 50 or more against this one."""
    with closing(_watch_table(db_path)) as db:
        saved = db.execute("select case_id, mo from watch order by case_id").fetchall()
    return [case_id for case_id, old in saved if rules.compare(mo, json.loads(old))[0] >= WEAK]
