"""Suffix postings over accepted records.

Every record is filed under each *proper* dotted suffix of its qname that
still carries two labels.  The full name is not a suffix of itself for query
purposes (the reference matches ``qname.endswith("." + suffix)``), so it is
left out.

Each bucket is kept pre-ranked by ``(-score, -stamp, id)``.  A question then
walks the front of the bucket and stops as soon as the floor or the cap is
reached, so the work is proportional to the answer rather than the bucket.

The payload is written as compact, deterministic JSON.  Only the accepted
records are stored; the postings, the vocabulary and the standing are derived
again on restore.  No wall clock value is written, so building the same batch
twice yields the same bytes.
"""

from __future__ import annotations

import json

from . import Budget
from .ingest import score_of

_MAGIC = "DT2"


def suffixes_of(qname):
    """Every proper dotted suffix of ``qname``.

    The reference matches ``qname.endswith("." + suffix)``, so each suffix is
    a tail of the name with at least one label left in front of it.
    """
    labels = qname.split(".")
    return [".".join(labels[start:]) for start in range(1, len(labels))]


def _rank_key(by_id):
    return lambda rid: (-by_id[rid]["score"], -by_id[rid]["stamp"], rid)


def _assemble(records):
    """Build the in-memory index around an ordered list of records."""
    records = list(records)
    by_id = {record["id"]: record for record in records}
    postings = {}
    for record in records:
        for suffix in suffixes_of(record["qname"]):
            bucket = postings.get(suffix)
            if bucket is None:
                bucket = postings[suffix] = []
            bucket.append(record["id"])
    key = _rank_key(by_id)
    for bucket in postings.values():
        bucket.sort(key=key)
    return {
        "records": records,
        "records_by_id": by_id,
        "postings": postings,
        "vocab": sorted(postings),
        "payload": records,
    }


def build(records, budget=None):
    """File every record under its suffixes; one unit per record, per new bucket."""
    budget = budget if budget is not None else Budget()
    records = list(records)
    by_id = {record["id"]: record for record in records}
    postings = {}
    for record in records:
        budget.spend(1)
        for suffix in suffixes_of(record["qname"]):
            bucket = postings.get(suffix)
            if bucket is None:
                budget.spend(1)
                bucket = postings[suffix] = []
            bucket.append(record["id"])
    key = _rank_key(by_id)
    for bucket in postings.values():
        bucket.sort(key=key)
    return {
        "records": records,
        "records_by_id": by_id,
        "postings": postings,
        "vocab": sorted(postings),
        "payload": records,
    }


def serialize(index):
    """Write the accepted records out as compact, deterministic bytes."""
    payload = {
        "magic": _MAGIC,
        "records": [
            [record["id"], record["stamp"], record["client"], record["qname"], record["qtype"]]
            for record in index["records"]
        ],
    }
    return json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    payload = json.loads(data.decode("utf-8"))
    if payload.get("magic") != _MAGIC:
        raise ValueError("unknown index payload")
    records = []
    for rid, stamp, client, qname, qtype in payload["records"]:
        qname = qname.lower()
        blob = qname.split(".", 1)[0]
        records.append(
            {
                "id": int(rid),
                "stamp": int(stamp),
                "client": client,
                "qname": qname,
                "qtype": qtype,
                "blob": blob,
                "score": score_of(blob),
            }
        )
    return _assemble(records)
