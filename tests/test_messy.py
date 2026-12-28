"""Checks for messy complaints."""
from parts import messy, reader


def test_spelling_is_fixed_but_other_words_stay():
    assert messy.fix_spelling("hospitel morng hndle") == "hospital morning handle"
    text = "My mother parked near the house and horse market"
    assert messy.fix_spelling(text) == text


def test_messy_complaint_is_read_and_organised():
    d = reader.extract("sir my bike ws parkd near hospitel gajuwaka morng time, hndle lock broken bike not there")
    assert d["method"] == "lock_broken" and d["area"] == "Gajuwaka"
    assert dict(d["organised"])["Where"] == "Hospital, Gajuwaka"
    assert dict(d["organised"])["What was taken"] == ""
    assert "Gajuwaka" in d["summary"]


def test_garbage_is_not_guessed():
    d = reader.extract("asdf qwer hello hello test 123")
    assert not any(d[f] for f in reader.FIELDS) and "not clear" in d["summary"]
    assert not any(reader.extract("")[f] for f in reader.FIELDS)


def test_visited_place_is_not_the_place_of_theft():
    d = reader.extract("I went to the market in the morning. When I came home my house back door was broken and gold necklace gone.")
    assert d["place"] == "house"
    assert reader.extract("I live in Gajuwaka. My scooter was stolen at Madhurawada, handle lock broken.")["area"] == "Madhurawada"
    assert reader.extract("I went to the market and somebody took my phone from my pocket.")["place"] == "market"


def test_nobody_stole_is_not_a_theft():
    assert reader.extract("Nobody stole my phone but my friend's scooter was taken, key was in it.")["theft_type"] == "Two-wheeler theft"


def test_more_everyday_words():
    assert reader.extract("na bandi raatri evaro teesukellaru, lock virigipoyindi")["method"] == "lock_broken"
    assert reader.extract("My shop shutter was broken yesterday nyt")["time_band"] == "night"
    assert reader.extract("My phone was taken from the hostel after lunch")["time_band"] == "afternoon"


def test_nothing_is_added_that_was_not_said():
    d = reader.extract("Gas agency people came and after they left my mother's bangles are missing")
    assert d["item"] == "bangles"
    d = reader.extract("A lady pulled my chain near the temple and ran away")
    assert d["theft_type"] == "Chain snatching" and d["method"] == ""


def test_officer_has_the_last_word():
    d = reader.correct({"theft_type": "House theft", "method": "back_door", "place": "moon", "item": "  old   radio ", "date": "2999-01-01"})
    assert (d["method"], d["place"], d["item"], d["date"]) == ("back_door", "", "old radio", "")
    assert reader.correct({"theft_type": "Shop theft", "method": "back_door"})["method"] == ""


def test_gold_chain_kept_at_home_is_house_theft():
    d = reader.extract("My house was locked for 3 days. Front door lock broken. TV and gold chain missing.")
    assert d["theft_type"] == "House theft" and d["item"] == "gold chain"
    assert reader.extract("A man on a bike snatched my gold chain near my house")["theft_type"] == "Chain snatching"


def test_not_stolen_is_not_a_theft():
    assert reader.extract("My phone is not stolen, I lost it somewhere in the bus")["theft_type"] == ""
    assert reader.extract("The phone was not stolen but my bike was stolen from the hostel")["theft_type"] != ""


def test_unclear_complaint_does_not_say_stolen():
    assert "was stolen" not in reader.extract("I want to complain about noisy neighbours at night")["summary"]
