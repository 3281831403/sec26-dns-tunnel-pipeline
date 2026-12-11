"""DNS tunnel triage pipeline.

Stages pass plain dicts.  These shapes are the frozen contract:

    Record = {"id": int, "stamp": int, "client": str, "qname": str,
              "qtype": str, "blob": str, "score": int}
    Hit    = {"id": int, "stamp": int, "client": str, "qname": str,
              "score": int}
    Spec   = {"suffix": str, "floor": int, "limit": int}

``qtype`` is one of the names in :data:`QTYPES`.

Every stage charges abstract units for the items it touches.  A caller may hand
in a :class:`Budget`; without one the stage charges a throw-away Budget, so
accounting never survives a call and two runs of the same batch read the same.
"""

__all__ = ["Budget", "QTYPES", "__version__"]

__version__ = "1"

QTYPES = ("A", "AAAA", "TXT", "MX", "CNAME", "NULL", "SRV")


class Budget:
    """Accumulates abstract work units."""

    __slots__ = ("units",)

    def __init__(self):
        self.units = 0

    def spend(self, amount=1):
        amount = int(amount)
        if amount > 0:
            self.units += amount

    def clear(self):
        self.units = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Budget(units=%d)" % self.units
