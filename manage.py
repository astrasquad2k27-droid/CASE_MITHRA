"""Commands: python manage.py setup | adduser NAME officer|supervisor | checklog | backup | aitest"""
import getpass
import os
import secrets
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = os.path.join(HERE, ".env")


def setup():
    if os.path.exists(ENV):
        return print("Setup was already done. Your .env file is not changed.")
    from cryptography.fernet import Fernet
    with open(ENV, "w") as f:
        f.write(f"SECRET_KEY={secrets.token_hex(32)}\nDATA_KEY={Fernet.generate_key().decode()}\nAI_MODE=off\nGROQ_API_KEY=\n")
    print("Done. Keep .env private. If DATA_KEY is lost, saved cases cannot be opened again.")


def ai_test():
    """Try the AI once with a made-up complaint and show what it does."""
    import time
    import app  # noqa: F401  (this also reads the .env file)
    from parts import reader
    text = ("sir nenu market ki vellinappudu naa scooter gudi daggara pettanu, sayantram 6 PM ki vachi chuste lock virigipoyi undi, "
            "scooter ledu. Gajuwaka lo jarigindi")
    mode = os.getenv("AI_MODE", "off").strip().lower()
    if mode not in ("ollama", "groq"): return print("AI is off. Set AI_MODE=ollama or AI_MODE=groq in the .env file first.")
    print(f"Asking {mode}. The first time can take a few minutes...")
    start = time.time()
    raw = reader.ask_ai(text)
    if not raw: return print("The AI did not answer. The app still works with its own rules.")
    print(f"Answered in {time.time() - start:.0f} seconds.\nDetails accepted:", reader.clean(raw))
    print("Summary from the AI:", raw.get("summary"))
    print("Summary check:", "passed" if reader.messy.safe_story(raw.get("summary"), text) else "NOT passed, so the app would not show it")


def main(words):
    if words[:1] == ["setup"]: return setup()
    if words[:1] == ["aitest"]: return ai_test()
    if words[:1] not in (["adduser"], ["checklog"], ["backup"]): return print(__doc__)
    from app import vault
    if words[0] == "adduser" and len(words) == 3:
        password = getpass.getpass("Password (10 characters or more, hidden while typing): ")
        if password != getpass.getpass("Same password again: "): return print("The passwords are different.")
        try: vault.add_user(words[1], password, words[2])
        except Exception as e: return print("Not added:", e)
        print("Added", words[1])
    elif words[0] == "checklog":
        line = vault.broken_log_line()
        bad = vault.changed_events()
        lost = vault.changed_evidence()
        print("The evidence files are unchanged." if not lost else f"WARNING: evidence files were changed: {lost}")
        print("The case history is clean." if not bad else f"WARNING: history lines were changed or removed: {bad}")
        print("The log is clean." if line is None else f"WARNING: log line {line} was changed or a line before it was removed.")
    elif words[0] == "backup": print("Saved", vault.backup(os.path.join(HERE, "backups")))
    else: print(__doc__)


if __name__ == "__main__": main(sys.argv[1:])
