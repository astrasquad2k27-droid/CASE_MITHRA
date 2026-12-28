"""MEMBER 3: GROUPER. Finds a series of similar cases with DBSCAN."""
import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.manifold import TSNE

from parts import rules

EPS = 15          # neighbours have a distance of 15 or less, so a score of 85 or more
MAP = {}          # the last map, so the page opens quickly
MIN_SAMPLES = 3   # a crowd needs 3 cases, counting the case itself


def position(case):
    """Return (latitude, longitude), or None when the place is unknown (saved as 0, 0)."""
    point = (case.get("latitude") or 0.0, case.get("longitude") or 0.0)
    return None if point == (0.0, 0.0) else point


def distance_table(cases):
    """Return a square table where distance = 100 - score, and 0 for a case with itself."""
    size = len(cases)
    table = [[0] * size for _ in range(size)]
    for i in range(size):
        for j in range(i + 1, size):  # each pair only once
            score, _, _ = rules.compare(cases[i]["mo"], cases[j]["mo"], position(cases[i]), position(cases[j]))
            table[i][j] = table[j][i] = 100 - score
    return table


def find_groups(cases):
    """Return one number for each case. The same number means the same group. -1 means a loner."""
    if not cases:
        return []
    model = DBSCAN(eps=EPS, min_samples=MIN_SAMPLES, metric="precomputed")
    return [int(label) for label in model.fit_predict(distance_table(cases))]


def map_positions(cases):
    """Return {case id: [x, y]} for the map, worked out from the same distances that DBSCAN uses (t-SNE).
    Similar cases land close together. The space between far groups means little, so the map is a guide, not a ruler.
    The answer is kept until a case changes, because it takes about a second."""
    if len(cases) < 10:
        return {c["record_id"]: [float(i), 0.0] for i, c in enumerate(cases)}
    key = tuple((c["record_id"], position(c), *(c["mo"].get(f) for f in rules.FIELDS)) for c in cases)
    if MAP.get("key") == key:
        return MAP["places"]
    table = np.array(distance_table(cases), float)
    points = TSNE(metric="precomputed", init="random", random_state=0, perplexity=min(12, len(cases) // 4)).fit_transform(table)
    MAP.update(key=key, places={c["record_id"]: [round(float(x), 1), round(float(y), 1)] for c, (x, y) in zip(cases, points)})
    return MAP["places"]


def group_reasons(cases):
    """Return the details that all the cases in one group share."""
    if not cases:
        return []
    reasons = []
    for field, name in rules.FIELDS.items():
        values = {case["mo"].get(field) for case in cases}
        if len(values) == 1:
            value = values.pop()
            if value:  # a missing detail is never a reason
                reasons.append(f"{name}: {rules.pretty(value)}")
    return reasons
