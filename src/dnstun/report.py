"""Run summary.

The summary is flat and deterministic: eleven counters plus the leading zones.
Nothing reads the wall clock, so the same batch always renders to the same
text.  Refused questions never touch any of these counters.
"""

from __future__ import annotations

import json

FIELDS = (
    "accepted",
    "rejected",
    "reject_reasons",
    "records",
    "suffixes",
    "requests",
    "hits",
    "cache_hits",
    "cache_misses",
    "top_zones",
    "version",
)


def _zone_of(qname):
    labels = qname.split(".")
    if len(labels) >= 3:
        return ".".join(labels[-3:])
    return qname


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]
    index = state["index"]
    cache = state["cache"]

    counts = {}
    for record in index["records"]:
        zone = _zone_of(record["qname"])
        counts[zone] = counts.get(zone, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))

    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": {code: stats["reject_reasons"][code]
                           for code in sorted(stats.get("reject_reasons", {}))},
        "records": len(index["records"]),
        "suffixes": len(index["vocab"]),
        "requests": int(stats.get("requests", 0)),
        "hits": int(stats.get("hits", 0)),
        "cache_hits": int(cache.hits),
        "cache_misses": int(cache.misses),
        "top_zones": [zone for zone, _ in ranked[:3]],
        "version": "1",
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True)
