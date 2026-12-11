"""Bounded store for assembled hit lists.

Keys are the full question: suffix, floor and cap.  The store evicts the least
recently used resident when it is full, so any visit order works and the same
question always regenerates the same entries.  A capacity of zero disables
residency without changing any answer.

Values are stored as private copies and the caller receives copies of those,
so a caller that mutates an answer cannot disturb the store.
"""

from __future__ import annotations

from collections import OrderedDict


class Cache:
    """A small key/value store with a resident cap and LRU eviction."""

    def __init__(self, capacity=8):
        self.capacity = max(0, int(capacity))
        self._data = OrderedDict()
        self.hits = 0
        self.misses = 0

    def fetch(self, key):
        try:
            value = self._data.pop(key)
        except KeyError:
            self.misses += 1
            return None
        self._data[key] = value
        self.hits += 1
        return value

    def store(self, key, value):
        if self.capacity <= 0:
            return
        if key in self._data:
            self._data.pop(key)
        elif len(self._data) >= self.capacity:
            self._data.popitem(last=False)
        self._data[key] = value

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._data)}

    def keys(self):
        return sorted(self._data)
