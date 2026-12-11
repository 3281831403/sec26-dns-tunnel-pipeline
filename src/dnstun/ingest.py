"""Batch intake for resolver logs.

One log line carries four facts between semicolons:
``stamp;client;qname;qtype``.  A line is taken only when the framing and every
fact survives the same reading the reference applies: a thirteen digit stamp
inside the accepted window, a dotted quad client, a lower cased name of at
most 253 characters whose labels are at most 63 characters and start and end
with a letter or digit, and a type from :data:`QTYPES`.

Intake charges one unit to frame a line and one unit for every field it walks.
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
    span = min(len(blob), 48) // 6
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
        budget.spend(1)
        text = line.strip()
        parts = text.split(";")
        if len(parts) != 4:
            refuse("bad_fields")
            continue
        stamp_text, client, qname, qtype = parts
        budget.spend(4)
        if len(stamp_text) != 13 or not stamp_text.isdigit():
            refuse("bad_stamp")
            continue
        stamp = int(stamp_text)
        if not STAMP_MIN <= stamp <= STAMP_MAX:
            refuse("bad_stamp")
            continue
        if not _quad_ok(client):
            refuse("bad_client")
            continue
        qname = qname.lower()
        if not _name_ok(qname):
            refuse("bad_qname")
            continue
        if qtype not in QTYPES:
            refuse("bad_qtype")
            continue
        blob = qname.split(".", 1)[0]
        records.append(
            {
                "id": len(records),
                "stamp": stamp,
                "client": client,
                "qname": qname,
                "qtype": qtype,
                "blob": blob,
                "score": score_of(blob),
            }
        )
    return records, reasons
