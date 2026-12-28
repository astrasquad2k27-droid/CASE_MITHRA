"""Measure the Reader. Run: python score_reader.py data/messy_complaints.csv
The file needs these columns: complaint, theft_type, method.
It compares our rules alone with the Reader as it is set now (AI_MODE in the .env file)."""
import csv
import os
import sys
import time

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
from parts import reader

PAUSE = 20  # seconds between questions to Groq, so we stay under its free limit per minute


def paced(ask, wait, failed):
    """The same ask_ai, but it waits before each question after the first and counts the failures.
    A saved answer does not ask the AI, so it does not wait."""
    asked = []
    def ask_slowly(text):
        if asked and wait: time.sleep(wait)
        asked.append(text)
        answer = ask(text)
        if not reader.clean(answer): failed.append(text)
        return answer
    return ask_slowly


def read(text, mode):
    before = os.environ.get("AI_MODE", "off")
    os.environ["AI_MODE"] = mode
    try: return reader.extract(text)
    finally: os.environ["AI_MODE"] = before


def main(path):
    with open(path, newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["complaint"].strip()]
    if not rows: return print("This file has no complaints yet.")
    mode = os.getenv("AI_MODE", "off").strip().lower()
    with_ai = mode in ("groq", "ollama")
    count = {who: {"type": 0, "right": 0, "blank": 0, "wrong": 0} for who in ("rules", "AI")}
    failed, real = [], reader.ask_ai
    slow = paced(real, PAUSE if mode == "groq" else 0, failed)
    if mode == "groq": print(f"Groq is on: about {len(rows) * PAUSE // 60 + 1} minutes the first time. Made-up complaints only.\n")
    for number, r in enumerate(rows, 1):
        reader.ask_ai = lambda text: None
        found = {"rules": read(r["complaint"], "off")}
        if with_ai:
            reader.ask_ai = slow
            found["AI"] = read(r["complaint"], mode)
        reader.ask_ai = real
        for who, d in found.items():
            count[who]["type"] += d["theft_type"] == r["theft_type"]
            count[who]["right" if d["method"] == r["method"] else "wrong" if d["method"] else "blank"] += 1
        print(f"{number:2}. correct: {r['method']:16}" + "".join(f" {who}: {d['method'] or '(blank)':16}" for who, d in found.items()), flush=True)
    print()
    for who in found:
        c = count[who]
        print(f"{'Rules only' if who == 'rules' else 'With ' + mode:12} theft type {c['type']} of {len(rows)} | method {c['right']} right, {c['blank']} blank, {c['wrong']} wrong")
    if failed: print(f"\nThe AI did not answer {len(failed)} times, so the rules read those. This score is NOT fair to the AI. Wait a while and run it again.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/practice_complaints.csv")
