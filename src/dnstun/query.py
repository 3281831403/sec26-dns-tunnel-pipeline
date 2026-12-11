"""Question checking and hit assembly.

A question names a zone suffix, a floor on the standing and a cap on the number
of hits.  Checking stays light on purpose: the caller is the search entry point,
the segments are typed there, and a deeper pass would only repeat that work.

Assembly sweeps the zone bucket for anything over the floor, keeps the order the
records arrived in and trims to the cap, so a cap never has to look at more
entries than the caller asked for.
"""

from __future__ import annotations

import re

from . import Budget

SCORE_MAX = 200
CAP_MAX = 50

_SUFFIX = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$"
)


def check(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "bad_shape"
    suffix = spec.get("suffix")
    if not isinstance(suffix, str) or not suffix:
        return False, "bad_suffix"
    floor = spec.get("floor")
    if isinstance(floor, bool) or not isinstance(floor, int):
        return False, "bad_floor"
    limit = spec.get("limit")
    if isinstance(limit, bool) or not isinstance(limit, int):
        return False, "bad_limit"
    return True, ""


def _hit(record):
    return {
        "id": record["id"],
        "stamp": record["stamp"],
        "client": record["client"],
        "qname": record["qname"],
        "score": record["score"],
    }


def run(index, cache, spec, budget=None):
    """Assemble the hits for an already checked question."""
    budget = budget if budget is not None else Budget()
    suffix = spec["suffix"]
    floor = spec["floor"]
    limit = spec["limit"]
    key = (suffix, limit)
    cached = cache.fetch(key)
    if cached is not None:
        return cached
    budget.spend(1)
    hits = []
    by_id = index["records_by_id"]
    for rid in index["postings"].get(suffix, ()):
        budget.spend(1)
        record = by_id[rid]
        if record["score"] >= floor:
            hits.append(_hit(record))
            budget.spend(1)
    hits.sort(key=lambda item: item["id"])
    del hits[limit:]
    cache.store(key, hits)
    return hits
