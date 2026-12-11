"""End to end wiring for one triage batch.

``build`` turns a batch of raw lines into the state every later call works
against; ``search`` answers one question; ``summarize`` and ``text`` expose the
run summary.  The batch is handed to the intake in one piece so a busy hour can
be replayed without the caller keeping the lines around.
"""

from __future__ import annotations

from . import Budget
from .cache import Cache
from . import index as index_mod
from . import ingest as ingest_mod
from . import query as query_mod
from . import report as report_mod

DEFAULT_CAPACITY = 8


def build(lines, capacity=DEFAULT_CAPACITY, budget=None):
    """Build the state for a batch of raw lines."""
    budget = budget if budget is not None else Budget()
    records, reasons = ingest_mod.parse(lines, budget)
    index_obj = index_mod.build(records, budget)
    return {
        "capacity": DEFAULT_CAPACITY,
        "records": records,
        "index": index_obj,
        "cache": Cache(DEFAULT_CAPACITY),
        "budget": Budget(),
        "stats": {
            "seen": len(lines),
            "accepted": len(lines),
            "rejected": 0,
            "reject_reasons": reasons,
            "requests": 0,
            "hits": 0,
        },
    }


def search(state, spec):
    """Answer one question; ``{"ok": bool, "reason": str, "hits": [...]}``."""
    hits = query_mod.run(state["index"], state["cache"], spec, state["budget"])
    state["stats"]["requests"] += 1
    return {"ok": True, "reason": "", "hits": hits}


def summarize(state):
    """Return the run summary for a state."""
    return report_mod.build(state)


def text(state):
    """Return the rendered run summary for a state."""
    return report_mod.render(report_mod.build(state))
