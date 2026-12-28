"""Checks for the case result: missing property, complaint check, explanations, connections and AI providers."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import app as site
from parts import ai, connect, explain, intake, matcher, reader

METER = "Two men came to our house in Seethammadhara at 2 PM to check the meter. After they left, my gold bangles were missing. Both wore helmets."
NOT_SURE = ["My purse is missing since yesterday. I am not sure where I kept it.", "I lost my phone somewhere in the bus. I do not know if someone took it.",
            "My brother took my bike without telling me and has not returned it.", "My phone fell from my pocket near the market.",
            "The gold chain is not in the almirah, my mother may have given it to my sister."]


def full(text, number=""):
    result = site.study(text, number)
    joined = connect.for_case(result, site.CASES)
    return result, joined, explain.explain(result, joined)


@pytest.mark.parametrize("text", NOT_SURE)
def test_missing_property_is_not_called_theft(text):
    d = reader.extract(text)
    assert d["doubt"] == "unsure" and not d["theft_type"] and "stolen" not in d["summary"] and "missing" in d["summary"]
    names = [r["key"] for r in full(text)[2]["rows"]]
    assert "taken" in names and len(names) >= 2  # theft stays possible, next to another explanation


@pytest.mark.parametrize("text", ["I lost my gold chain, two boys on a bike pulled it.", "My scooter was stolen from the market.", "I fell asleep in the train and my bag was stolen."])
def test_a_real_theft_is_still_a_theft(text):
    assert reader.extract(text)["doubt"] == "" and reader.extract(text)["theft_type"]


def test_officer_can_say_it_was_a_theft():
    d = reader.extract(NOT_SURE[1])
    assert reader.correct({**d, "theft_type": "Mobile phone theft", "method": "pickpocket"}).get("doubt", "") == ""
    assert reader.correct({**d, "area": "Gajuwaka"})["doubt"] == "unsure"


def test_every_mark_has_a_reason_and_a_source():
    _, _, e = full(METER)
    sources = {f["id"]: f["source"] for f in e["facts"]}
    for row in e["rows"]:
        for cell in row["cells"]:
            assert cell["why"] and sources[cell["fact"]] and cell["mark"] in ("for", "against", "")


def test_method_alone_does_not_choose_between_series_and_common():
    _, _, e = full(METER)
    method = next(f for f in e["facts"] if f["kind"] == "method")
    assert "Does not separate" in method["note"]


def test_names_in_a_complaint_stay_out_of_the_explanations():
    _, _, e = full(METER + " I suspect my neighbour Ramesh.")
    assert "Ramesh" not in json.dumps([e["rows"], e["actions"], e["trace"], [f["text"] for f in e["facts"]]])


def test_removing_a_fact_never_adds_support():
    count = lambda text: sum(r["for"] for r in full(text)[2]["rows"])
    assert count(METER) > count(METER.replace(" Both wore helmets.", "")) and not full("hello")[2]["rows"]


def test_video_that_can_be_lost_comes_first():
    assert full(METER)[2]["actions"][0]["key"] == "cctv"
    assert full(METER + " There is no CCTV.")[2]["actions"][0]["text"].startswith("Ask shops")


def test_complaint_check_asks_and_never_fills():
    states = {c["key"]: c["state"] for c in intake.check(full(METER)[0]["case"])}
    assert states["method"] == "said" and states["time"] == "unclear" and states["value"] == states["serial"] == states["last_seen"] == "missing"


def test_statements_that_do_not_fit_are_shown_not_decided():
    text = "At 10 PM my house lock was broken in the morning. Nothing was broken. Nobody saw anyone but two men came."
    assert len(intake.clashes(site.study(text)["case"])) == 3
    assert intake.clashes(site.study(METER)["case"]) == []


def test_connections_show_proof_and_hide_numbers():
    car = next(c for c in site.CASES if c["suspect_vehicle"])
    _, joined, _ = full(METER, car["suspect_vehicle"])
    assert joined[0]["kind"] == "exact" and car["suspect_vehicle"] not in json.dumps(joined) and "*" in joined[0]["proof"]
    assert {j["kind"] for j in joined} == {"exact", "similar"}


def test_same_property_number_is_an_exact_connection():
    phone = next(c for c in site.CASES if c["property_id_no"].startswith("FAKE-IMEI"))
    result = site.study("I found out my phone is missing.", more={"property_id_no": phone["property_id_no"]})
    assert ("exact", phone["record_id"]) in [(j["kind"], j["case"]) for j in connect.for_case(result, site.CASES)]


def test_series_show_the_weak_pair_and_only_real_lines():
    for s in connect.series(site.CASES):
        assert s["weakest"][0] == min(p[0] for p in s["pairs"])
        lines = connect.graph(s)["edges"]
        assert len(lines) == sum(p[0] >= matcher.STRONG for p in s["pairs"]) and lines


def test_new_pages_open(officer):
    site.ON_SCREEN.clear()
    assert "Investigation Workspace" in officer.get("/result", follow_redirects=True).text
    officer.post("/", data={"complaint": METER, "token": officer.token()})
    page = officer.get("/result", follow_redirects=True).text + officer.get("/matches", follow_redirects=True).text
    for words in ("Investigation findings", "Possible explanation", "Collect camera video", "What is missing", "Recommended next step", "DEMO-125"): assert words in page
    assert "Least alike pair" in officer.get("/connections").text and officer.get("/ai").status_code == 403


# ---------- AI providers ----------
class FakeOllama(BaseHTTPRequestHandler):
    """A small stand-in for Ollama, so the real request and answer are tested without a model."""
    def reply(self, data):
        body = json.dumps(data).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self): self.reply({"models": [{"name": "small:1b"}]})
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.reply({"message": {"content": '{"theft_type": "Shop theft", "method": "roof"}'}, "prompt_eval_count": 40, "eval_count": 9})
    def log_message(self, *a): pass


@pytest.fixture
def ollama(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("AI_MODE", "ollama"); monkeypatch.setenv("OLLAMA_MODEL", "small:1b"); monkeypatch.setenv("OLLAMA_URL", f"http://127.0.0.1:{server.server_port}")
    ai.LOG.clear()
    yield
    server.shutdown()


def test_local_ai_answers_and_is_logged_without_the_complaint(ollama):
    assert ai.status()["ready"] and reader.extract("Zebra curtains went out from the top somehow")["method"] == "roof"
    assert ai.LOG[0]["ok"] and ai.LOG[0]["tokens"] == 49 and "Zebra" not in json.dumps(list(ai.LOG))


def test_missing_model_is_explained(ollama, monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "other:4b")
    assert not ai.status()["ready"] and "ollama pull other:4b" in ai.status()["message"]


def test_failed_local_ai_never_goes_online(monkeypatch):
    monkeypatch.setenv("AI_MODE", "ollama"); monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:9"); monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.setitem(ai.PROVIDERS["groq"], "ask", lambda *a: pytest.fail("sent online"))
    ai.LOG.clear()
    assert reader.extract("My Vivo phone was taken while charging in the big hospital ward")["method"] == "charging"
    assert not ai.LOG[0]["ok"] and ai.LOG[0]["provider"] == "Ollama"


def test_group_map_is_worked_out_and_has_every_case():
    from parts import grouper, rules
    lonely = {"record_id": "CASE-9999", "mo": rules.extract("hello"), "latitude": 0.0, "longitude": 0.0}
    cases = site.CASES + [lonely]
    places, table = grouper.map_positions(cases), grouper.distance_table(cases)
    assert set(places) == {c["record_id"] for c in cases}
    far = lambda a, b: sum((p - q) ** 2 for p, q in zip(places[a], places[b])) ** .5
    close = [far(cases[i]["record_id"], cases[j]["record_id"]) for i in range(200) for j in range(i) if table[i][j] <= 15]
    apart = [far(cases[i]["record_id"], cases[j]["record_id"]) for i in range(200) for j in range(i) if table[i][j] >= 80]
    assert sum(close) / len(close) < sum(apart) / len(apart) / 2


def test_editing_another_detail_keeps_the_doubt(officer):
    officer.post("/", data={"complaint": NOT_SURE[1], "token": officer.token()})
    officer.post("/correct", data={"area": "Gajuwaka", "token": officer.token()})
    assert "Theft is not established" in officer.get("/result", follow_redirects=True).text
    officer.post("/correct", data={"theft_type": "Mobile phone theft", "method": "pickpocket", "token": officer.token()})
    assert "Theft is not established" not in officer.get("/result", follow_redirects=True).text
