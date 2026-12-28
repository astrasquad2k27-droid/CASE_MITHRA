
"""MEMBER 4: LINKER. Joins cases that share an exact detail,
such as a vehicle number.
"""

from itertools import combinations


LINK_FIELDS = [
    "suspect_vehicle",
    "suspect_phone",
    "suspect_account"
]


def _normalise(value):
    """Ignore spaces, dashes and letter case when comparing identifiers."""

    if value is None:
        return ""

    return "".join(str(value).split()).replace("-", "").upper()


def find_links(cases):
    """
    Find pairs of cases sharing the same vehicle, phone or account.

    Returns:
        [(first_id, second_id, field, shared_value)]
    """

    groups = {}

    for case in cases:
        case_id = case.get("record_id")

        if not case_id:
            continue

        for field in LINK_FIELDS:
            value = case.get(field)
            normalised_value = _normalise(value)

            if not normalised_value:
                continue

            key = (field, normalised_value)

            groups.setdefault(key, set()).add(case_id)

    links = []

    for (field, normalised_value), case_ids in groups.items():

        for first, second in combinations(sorted(case_ids), 2):
            links.append(
                (first, second, field, normalised_value)
            )

    return links


def hide_number(value):
    """Hide all characters except the last four."""

    if value is None:
        return ""

    text = str(value)

    if len(text) <= 4:
        return "*" * len(text)

    return "*" * (len(text) - 4) + text[-4:]


def graph_data(links):
    """
    Convert case links into graph nodes and edges.

    Nodes represent individual cases.
    Edges represent shared identifiers.
    """

    nodes = {}
    edges = []

    for first, second, field, value in links:

        if first not in nodes:
            nodes[first] = {
                "id": first,
                "label": str(first)
            }

        if second not in nodes:
            nodes[second] = {
                "id": second,
                "label": str(second)
            }

        edges.append({
            "from": first,
            "to": second,
            "label": f"Shared {field}: {hide_number(value)}"
        })

    return {
        "nodes": list(nodes.values()),
        "edges": edges
    }
