"""End to end wiring for one triage batch.

``build`` turns a batch of raw lines into the state every later call works
against; ``search`` answers one question; ``summarize`` and ``text`` expose the
run summary.  The batch is handed to the intake in one piece so a busy hour can
be replayed without the caller keeping the lines around.

Build accounting is paid from the caller's budget when one is supplied.  The
state keeps its own budget, so query accounting starts at zero for every build
and the same set of questions always costs the same.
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
    lines = list(lines)
    records, reasons = ingest_mod.parse(lines, budget)
    index_obj = index_mod.build(records, budget)
    return {
        "capacity": int(capacity),
        "records": records,
        "index": index_obj,
        "cache": Cache(int(capacity)),
        "budget": Budget(),
        "stats": {
            "seen": len(lines),
            "accepted": len(records),
            "rejected": len(lines) - len(records),
            "reject_reasons": reasons,
            "requests": 0,
            "hits": 0,
        },
    }


def search(state, spec):
    """Answer one question; ``{"ok": bool, "reason": str, "hits": [...]}``."""
    ok, reason = query_mod.check(spec)
    if not ok:
        return {"ok": False, "reason": reason, "hits": []}
    hits = query_mod.run(state["index"], state["cache"], spec, state["budget"])
    state["stats"]["requests"] += 1
    state["stats"]["hits"] += len(hits)
    return {"ok": True, "reason": "", "hits": hits}


def summarize(state):
    """Return the run summary for a state."""
    return report_mod.build(state)


def text(state):
    """Return the rendered run summary for a state."""
    return report_mod.render(report_mod.build(state))
