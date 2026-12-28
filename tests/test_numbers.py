import app as site
from parts import messy


def send(officer, text, **more):
    return officer.post("/", data={"complaint": text, "token": officer.token(), **more})


def case(): return site.ON_SCREEN["asha"]["case"]


def test_numbers_are_found_in_many_styles():
    for text in ("they came on AP 31 AB 1234", "bike no ap-31-ab-1234", "AP.31.AB.1234 car"):
        assert messy.find_numbers(text) == [("suspect_vehicle", "AP31AB1234")]
    assert messy.find_numbers("call from +91 98765 43210, paid to cheat.one@ybl") == [("suspect_phone", "9876543210"), ("suspect_account", "cheat.one@ybl")]
    assert messy.find_numbers("At 10 AM on 25 12 2026 two men took 50000 rupees, FIR 1234") == []


def test_a_number_is_never_linked_before_the_officer_says_whose(officer):
    send(officer, "My bike AP31AB1234 was stolen in Gajuwaka. My number is 9876543210")
    assert not case()["suspect_vehicle"] and not case()["suspect_phone"]
    page = officer.get("/ask", follow_redirects=True).text
    assert "AP31AB1234" in page and "9876543210" in page
    officer.post("/ask", data={"whose_0": "own", "whose_1": "own", "token": officer.token()})
    assert not case()["suspect_vehicle"] and not case()["suspect_phone"]


def test_thief_numbers_are_saved_and_linked(officer):
    send(officer, "Two men on AP 31 AB 7788 snatched my gold chain in Gajuwaka")
    officer.post("/ask", data={"whose_0": "thief", "suspect_phone": "9000012345", "token": officer.token()})
    first = site.ON_SCREEN["asha"]["saved_as"]
    assert case()["suspect_vehicle"] == "AP31AB7788" and case()["suspect_phone"] == "9000012345"
    send(officer, "House theft in Pendurthi", vehicle="ap31ab7788")
    assert first in site.ON_SCREEN["asha"]["linked"]
    officer.get(f"/open/{first}")
    assert case()["suspect_phone"] == "9000012345"


def test_a_wrong_number_can_be_removed(officer):
    send(officer, "House theft in Pendurthi", vehicle="AP31AB9999")
    officer.post("/correct", data={"theft_type": "House theft", "suspect_vehicle": "", "token": officer.token()})
    assert not case()["suspect_vehicle"]


def test_half_remembered_numbers_are_found():
    assert messy.find_parts("their bike was AP 711B and they ran") == ["AP 711B"]
    assert messy.find_parts("bike number ending 7788") == ["7788"]
    assert messy.find_parts("last 4 digits 7788 only i saw") == ["7788"]
    assert messy.find_parts("one or 2 men came up 3 steps at 9 pm, AP31AB1234") == []


def test_what_the_officer_types_is_sorted():
    assert messy.split_vehicle("AP 31 AB 1234") == ("AP 31 AB 1234", "")
    assert messy.split_vehicle("AP 711B") == ("", "AP711B")
    assert messy.split_vehicle("not known") == messy.split_vehicle("12") == ("", "")


def test_a_part_gives_a_hint_but_never_a_link(officer):
    send(officer, "House theft in Pendurthi", vehicle="AP31AB4455")
    first = site.ON_SCREEN["asha"]["saved_as"]
    send(officer, "Two men pulled my gold chain in Gajuwaka, bike number ending 4455")
    officer.post("/ask", data={"whose_0": "thief", "token": officer.token()})
    now = site.ON_SCREEN["asha"]
    assert now["case"]["partial_vehicle"] == "4455" and not now["case"]["suspect_vehicle"] and not now["linked"]
    assert [p["case"] for p in now["possible"]] == [first]
    assert "Vehicle numbers that may match" in officer.get("/matches", follow_redirects=True).text
    officer.get(f"/open/{now['saved_as']}")
    assert case()["partial_vehicle"] == "4455"


def test_one_wrong_letter_and_a_stolen_bike_are_hints(officer):
    send(officer, "My bike AP31XY6601 was stolen in Gajuwaka, handle lock broken")
    officer.post("/ask", data={"whose_0": "own", "token": officer.token()})
    stolen = site.ON_SCREEN["asha"]["saved_as"]
    send(officer, "Two men pulled my gold chain in Gajuwaka", vehicle="AP31XY6601")
    assert any(p["case"] == stolen and "stolen" in p["text"] for p in site.ON_SCREEN["asha"]["possible"])
    send(officer, "Two men pulled my gold chain in Gajuwaka", vehicle="AP31XY6607")
    assert any(p["case"] == stolen and "only one" in p["text"] for p in site.ON_SCREEN["asha"]["possible"])


def test_more_than_one_number_is_kept(officer):
    send(officer, "They came on AP31QA1111 and another bike AP31QA2222 and pulled my gold chain")
    officer.post("/ask", data={"whose_0": "thief", "whose_1": "thief", "token": officer.token()})
    assert case()["suspect_vehicle"] == "AP31QA1111" and case()["other_vehicles"] == ["AP31QA2222"]
    officer.post("/correct", data={"theft_type": "Chain snatching", "token": officer.token()})
    assert case()["other_vehicles"] == ["AP31QA2222"]


def test_two_half_numbers_are_both_used(officer):
    send(officer, "My bike AP07CX1118 was stolen in Gajuwaka, handle lock broken")
    officer.post("/ask", data={"whose_0": "own", "token": officer.token()})
    stolen = site.ON_SCREEN["asha"]["saved_as"]
    send(officer, "Two men pulled my gold chain in Gajuwaka. number AP 711 1 I think, last 4 digits 1118")
    officer.post("/ask", data={"whose_0": "thief", "whose_1": "thief", "token": officer.token()})
    hint = next(p["text"] for p in site.ON_SCREEN["asha"]["possible"] if p["case"] == stolen)
    assert "AP7111" in hint and "1118" in hint
