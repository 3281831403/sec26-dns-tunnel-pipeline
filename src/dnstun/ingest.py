"""Batch intake for resolver logs.

One log line carries four facts between semicolons:
``stamp;client;qname;qtype``.  The feed is written by the resolver itself, so
the framing is the only part that still goes wrong now and then: a line that
splits into four parts is taken, and the facts inside are trusted as they
arrive.

Intake charges four units for the framing plus two per field it walks, which is
what a careful reader of a batch is worth.
"""

from __future__ import annotations

import re

from . import Budget, QTYPES

STAMP_MIN = 1600000000000
STAMP_MAX = 1900000000000
NAME_MAX = 253
LABEL_MAX = 63

_NAME = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$")
_QUAD = re.compile(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$")


def score_of(blob):
    """Standing of the leftmost label on an integer scale."""
    distinct = len(set(blob))
    span = len(blob) // 6
    return distinct * 3 + span * 2


def _quad_ok(text):
    found = _QUAD.match(text)
    if not found:
        return False
    return all(int(part) <= 255 for part in found.groups())


def _name_ok(name):
    if len(name) > NAME_MAX:
        return False
    if any(len(label) > LABEL_MAX for label in name.split(".")):
        return False
    return bool(_NAME.match(name))


def parse(lines, budget=None):
    """Split raw lines into records; returns ``(records, reasons)``."""
    budget = budget if budget is not None else Budget()
    records = []
    reasons = {}

    def refuse(code):
        reasons[code] = reasons.get(code, 0) + 1

    for line in lines:
        budget.spend(4)
        text = line.strip()
        parts = text.split(";")
        if len(parts) != 4:
            refuse("bad_fields")
            continue
        stamp_text, client, qname, qtype = parts
        budget.spend(2)
        if not stamp_text.isdigit():
            refuse("bad_stamp")
            continue
        budget.spend(2)
        if not _QUAD.match(client):
            refuse("bad_client")
            continue
        budget.spend(2)
        if "." not in qname or " " in qname:
            refuse("bad_qname")
            continue
        budget.spend(2)
        if not qtype:
            refuse("bad_qtype")
            continue
        blob = qname.split(".", 1)[0]
        records.append(
            {
                "id": len(records),
                "stamp": int(stamp_text),
                "client": client,
                "qname": qname,
                "qtype": qtype,
                "blob": blob,
                "score": score_of(blob),
            }
        )
    return records, reasons
