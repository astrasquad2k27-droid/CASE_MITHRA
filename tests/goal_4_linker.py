from parts import linker

CASES = [{"record_id": "A", "suspect_vehicle": "AP99 ZZ-12"}, {"record_id": "B", "suspect_vehicle": "ap99zz12"},
         {"record_id": "C", "suspect_vehicle": ""}, {"record_id": "D"}, {"record_id": "E", "suspect_phone": ""}]


def test_same_number_joins_and_blank_does_not():
    links = linker.find_links(CASES)
    assert len(links) == 1
    assert set(links[0][:2]) == {"A", "B"} and links[0][2] == "suspect_vehicle"


def test_numbers_are_hidden_on_screen():
    assert linker.hide_number("AP99ZZ7001") == "******7001"


def test_graph_has_dots_and_lines():
    graph = linker.graph_data(linker.find_links(CASES))
    assert graph["nodes"] and graph["edges"]


def test_sample_data_has_made_up_links():
    import app as site
    assert linker.find_links(site.CASES), "Add made-up shared numbers to data/theft_firs.csv"
