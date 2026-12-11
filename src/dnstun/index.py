"""Suffix postings over accepted records.

A triage question names a zone, so every record is filed under each dotted
suffix of its qname that still carries two labels - the full name included.
Buckets keep the order records arrived in, which mirrors the batch the analyst
handed over and keeps a later sweep easy to follow by eye.

The payload is kept next to the postings so a lookup can materialise a hit
without a second pass over the source.

Serialisation writes the whole structure as JSON with one space of indentation:
easy to inspect by hand, which matters while the field names are still moving.
"""

from __future__ import annotations

import json
import time

from . import Budget

_MAGIC = "DT1"


def suffixes_of(qname):
    """Every dotted suffix of ``qname`` that keeps at least two labels."""
    labels = qname.split(".")
    return [".".join(labels[start:]) for start in range(len(labels) - 1)]


def build(records, budget=None):
    """File every record under its suffixes; one unit per record and per filing."""
    budget = budget if budget is not None else Budget()
    postings = {}
    for record in records:
        budget.spend(1)
        for suffix in suffixes_of(record["qname"]):
            budget.spend(1)
            postings.setdefault(suffix, []).append(record["id"])
    return {
        "records": list(records),
        "records_by_id": {record["id"]: record for record in records},
        "postings": postings,
        "vocab": sorted(postings),
        "payload": [dict(record) for record in records],
    }


def serialize(index):
    """Write the index out as bytes."""
    payload = {
        "magic": _MAGIC,
        "built_at": round(time.time(), 6),
        "records": index["payload"],
        "vocab": index["vocab"],
        "postings": {suffix: list(ids) for suffix, ids in index["postings"].items()},
    }
    return json.dumps(payload, indent=1, sort_keys=True).encode("utf-8")


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    payload = json.loads(data.decode("utf-8"))
    if payload.get("magic") != _MAGIC:
        raise ValueError("unknown index payload")
    records = payload["records"]
    postings = {suffix: list(ids) for suffix, ids in payload["postings"].items()}
    return {
        "records": list(records),
        "records_by_id": {record["id"]: record for record in records},
        "postings": postings,
        "vocab": sorted(postings),
        "payload": [dict(record) for record in records],
    }
