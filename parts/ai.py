"""AI PROVIDERS. One place that talks to an AI model, so the other parts do not care which one is used.

ask()     send a chat, get a dictionary back, or None. The rules then do the work.
status()  is the chosen model ready? Shown on the AI page.
LOG       the last calls: provider, model, time taken and tokens. Never the complaint itself.

A failed local model never falls back to an online one. Only the AI_MODE setting in .env can choose online AI."""
import json
import os
import time
import urllib.request
from collections import deque
from datetime import datetime

LOG = deque(maxlen=50)
OLLAMA = "http://localhost:11434"


def _ollama(chat, model):
    body = {"model": model, "messages": chat, "stream": False, "format": "json", "think": False, "options": {"temperature": 0}}
    request = urllib.request.Request(os.getenv("OLLAMA_URL", OLLAMA) + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=180) as answer:
        reply = json.load(answer)
    return reply["message"]["content"], reply.get("prompt_eval_count", 0) + reply.get("eval_count", 0)


def _groq(chat, model):
    from groq import Groq
    answer = Groq(timeout=30).chat.completions.create(model=model, messages=chat, temperature=0, response_format={"type": "json_object"})
    return answer.choices[0].message.content, getattr(getattr(answer, "usage", None), "total_tokens", 0) or 0


def _ollama_ready(model):
    with urllib.request.urlopen(os.getenv("OLLAMA_URL", OLLAMA) + "/api/tags", timeout=2) as answer:
        names = [m["name"] for m in json.load(answer)["models"]]
    return "" if model in names or model + ":latest" in names else f"Ollama is running, but this model is not installed. Run: ollama pull {model}"


def _groq_ready(model):
    import groq  # noqa: F401
    return "" if os.getenv("GROQ_API_KEY", "").strip() else "Add GROQ_API_KEY to the .env file."


# To add a provider: write the two functions and add one line here.
PROVIDERS = {
    "ollama": {"name": "Ollama", "local": True, "ask": _ollama, "ready": _ollama_ready, "setting": "OLLAMA_MODEL", "model": "qwen3.5:4b"},
    "groq": {"name": "Groq", "local": False, "ask": _groq, "ready": _groq_ready, "setting": "GROQ_MODEL", "model": "openai/gpt-oss-20b"},
}


def chosen():
    """(provider or None, model name) from the settings."""
    provider = PROVIDERS.get(os.getenv("AI_MODE", "off").strip().lower())
    return provider, provider and (os.getenv(provider["setting"], "").strip() or provider["model"])


def ask(chat, task):
    """Return the AI's answer as a dictionary, or None if the AI is off or fails."""
    provider, model = chosen()
    if not provider: return None
    start, line = time.perf_counter(), {"at": datetime.now().isoformat(timespec="seconds"), "task": task, "provider": provider["name"], "local": provider["local"], "model": model}
    try:
        text, tokens = provider["ask"](chat, model)
        answer = json.loads(text)
        if not isinstance(answer, dict): raise ValueError("not a dictionary")
        line.update(ok=True, tokens=tokens, error="")
    except Exception as error:
        print("AI not used, the rules will read this one:", type(error).__name__)
        answer = None
        line.update(ok=False, tokens=0, error=type(error).__name__)
    LOG.appendleft({**line, "seconds": round(time.perf_counter() - start, 1)})
    return answer


def status():
    """What the AI page shows. Nothing from any case is sent."""
    provider, model = chosen()
    if not provider:
        return {"on": False, "ready": False, "name": "Off", "model": "", "local": True, "message": "The app reads with its own rules."}
    try: problem = provider["ready"](model)
    except Exception as error: problem = f"{provider['name']} could not be reached ({type(error).__name__})."
    return {"on": True, "ready": not problem, "name": provider["name"], "model": model, "local": provider["local"], "message": problem or "Ready."}
