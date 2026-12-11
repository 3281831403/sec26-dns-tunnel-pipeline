"""Question checking and hit assembly.

A question names a zone suffix, a floor on the standing and a cap on the number
of hits.  Checking rejects anything that is not exactly that shape, before any
state is touched.

Assembly walks a pre-ranked bucket, which is ordered by ``(-score, -stamp,
id)``; the floor therefore cuts the bucket at a point and the cap stops the
walk early.  Values handed to the caller are fresh copies, so mutating an
answer cannot disturb a resident or a later answer.
"""

from __future__ import annotations

import re

from . import Budget

SCORE_MAX = 200
CAP_MAX = 50
NAME_MAX = 253
LABEL_MAX = 63

_SUFFIX = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$"
)
_SPEC_KEYS = frozenset(("suffix", "floor", "limit"))


def check(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "bad_shape"
    if frozenset(spec) != _SPEC_KEYS:
        return False, "bad_keys"
    suffix = spec["suffix"]
    if not isinstance(suffix, str) or not suffix:
        return False, "bad_suffix"
    if len(suffix) > NAME_MAX or any(len(label) > LABEL_MAX for label in suffix.split(".")):
        return False, "bad_suffix"
    if not _SUFFIX.match(suffix):
        return False, "bad_suffix"
    floor = spec["floor"]
    if isinstance(floor, bool) or not isinstance(floor, int) or not 0 <= floor <= SCORE_MAX:
        return False, "bad_floor"
    limit = spec["limit"]
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= CAP_MAX:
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
    key = (suffix, floor, limit)
    cached = cache.fetch(key)
    if cached is not None:
        return [dict(hit) for hit in cached]

    budget.spend(1)
    hits = []
    by_id = index["records_by_id"]
    for rid in index["postings"].get(suffix, ()):
        if len(hits) >= limit:
            break
        record = by_id[rid]
        if record["score"] < floor:
            break
        hits.append(_hit(record))
        budget.spend(1)

    cache.store(key, [dict(hit) for hit in hits])
    return [dict(hit) for hit in hits]
