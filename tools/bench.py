"""Print the current value of every counted target next to its threshold.

Run from the repository root::

    python tools/bench.py

The batch is generated here, so the numbers move only when the implementation
moves.  Every line is one target: current value, comparison, threshold, verdict.
The last line is the same set of numbers in machine readable form.
"""

from __future__ import annotations

import gc
import json
import random
import re
import sys
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dnstun import Budget, index, pipeline  # noqa: E402

CORPUS = 400
BAD = 16
QUERIES = 32
CAPACITY = 8

LARGE_CORPUS = 4000
LARGE_BAD = 160
LARGE_QUERIES = 320

ACC_MIN = 0.95
QOPS_MAX = 266
QOPS_ONE_MAX = 92
WARM_RATIO_MAX = 0.05
BYTES_MAX = 74956
BUILD_MAX = 3243
LARGE_QOPS_MAX = 2876
LARGE_MEM_MAX = 3647714
ACCEPTED = CORPUS - BAD
LARGE_ACCEPTED = LARGE_CORPUS - LARGE_BAD

ZONES = ("ops.example.com", "edge.cdn-net.net", "lab.internal-mesh.io",
         "auth.example.com", "vpn.cdn-net.net", "dns.internal-mesh.io",
         "mail.example.com", "cache.cdn-net.net")
HOSTS = ("auth", "cache", "gw", "relay", "smtp", "vpn")
QTYPES = ("A", "AAAA", "TXT", "MX", "CNAME", "NULL", "SRV")
WORDS = ("alpha", "bravo", "cache", "delta", "edge", "flint", "gamma", "hotel",
         "igloo", "juno", "kilo", "lima", "mango", "nova", "oscar", "pluto",
         "quartz", "romeo", "sierra", "tango", "uniform", "victor", "whisky",
         "xenon", "yankee", "zulu", "orbit", "prism", "shard", "vault",
         "wick", "zephyr")
WIDTHS = (18, 24, 30, 36, 44, 54, 60, 63)

_QUAD = re.compile(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$")
_NAME = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$")
_HEX = "0123456789abcdef"

EXPECTED_FIELDS = {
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
}


def make_lines(seed, n):
    """Deterministic batch of well formed resolver lines."""
    rng = random.Random(seed)
    stamp = 1700000000000
    out = []
    for _ in range(n):
        stamp += rng.randint(5, 40)
        zone = rng.choice(ZONES)
        host = rng.choice(HOSTS)
        if rng.random() < 0.45:
            width = rng.choice(WIDTHS)
            blob = "".join(rng.choice(_HEX) for _ in range(width))
        else:
            blob = rng.choice(WORDS) + str(rng.randint(0, 99))
        qname = "%s.%s.%s" % (blob, host, zone)
        if rng.random() < 0.10:
            qname = qname.upper()
        client = "10.%d.%d.%d" % (rng.randint(0, 12), rng.randint(0, 220), rng.randint(1, 250))
        out.append("%d;%s;%s;%s" % (stamp, client, qname, rng.choice(QTYPES)))
    return out


def bad_lines():
    """Sixteen broken lines, spread over the five refusal codes."""
    t = "1600000000000"
    c = "10.0.0.1"
    z = ZONES[0]
    return [
        "no-semicolons-here",
        "%s;%s;%s" % (t, c, z),
        "%s;%s;%s;A;extra" % (t, c, z),
        "1600000000;%s;%s;A" % (c, z),
        "1950000000000;%s;%s;A" % (c, z),
        "160000000000x;%s;%s;A" % (c, z),
        "%s;10.0.0;%s;A" % (t, z),
        "%s;10.0.0.256;%s;A" % (t, z),
        "%s;resolver-7;%s;A" % (t, z),
        "%s;%s;localhost;A" % (t, c),
        "%s;%s;-ops.example.com;A" % (t, c),
        "%s;%s;%s.example.com;A" % (t, c, "k" * 70),
        "%s;%s;bad_.example.com;A" % (t, c),
        "%s;%s;%s;AXFR" % (t, c, z),
        "%s;%s;%s;a" % (t, c, z),
        "%s;%s;%s;" % (t, c, z),
    ]


def malformed_24():
    """Twenty four broken lines: five / five / five / five / four by code."""
    t = "1600000000000"
    c = "10.0.0.1"
    z = ZONES[0]
    return [
        "no-semicolons-at-all",
        "%s;%s;%s" % (t, c, z),
        "%s;%s;%s;A;extra" % (t, c, z),
        ";;;",
        "",
        "1600000000;%s;%s;A" % (c, z),
        "1950000000000;%s;%s;A" % (c, z),
        "1600000000000x;%s;%s;A" % (c, z),
        "abcdefghijklm;%s;%s;A" % (c, z),
        "1500000000000;%s;%s;A" % (c, z),
        "%s;10.0.0;%s;A" % (t, z),
        "%s;10.0.0.256;%s;A" % (t, z),
        "%s;resolver-7;%s;A" % (t, z),
        "%s;::1;%s;A" % (t, z),
        "%s;10.0.0.1.2;%s;A" % (t, z),
        "%s;%s;localhost;A" % (t, c),
        "%s;%s;-ops.example.com;A" % (t, c),
        "%s;%s;%s.example.com;A" % (t, c, "k" * 70),
        "%s;%s;bad_.example.com;A" % (t, c),
        "%s;%s;ops..example.com;A" % (t, c),
        "%s;%s;%s;AXFR" % (t, c, z),
        "%s;%s;%s;a" % (t, c, z),
        "%s;%s;%s;" % (t, c, z),
        "%s;%s;%s; A" % (t, c, z),
    ]


def batch_with_rejects(seed, total, bad):
    """A batch of ``total`` lines that carries ``bad`` broken ones."""
    good = make_lines(seed, total - bad)
    half = len(good) // 2
    noisy = bad_lines() * (bad // len(bad_lines()))
    return good[:half] + noisy + good[half:]


def score_ref(blob):
    return len(set(blob)) * 3 + (min(len(blob), 48) // 6) * 2


def parse_reference(lines):
    """Independent reading of a batch, used as ground truth."""
    records = []
    for line in lines:
        parts = line.strip().split(";")
        if len(parts) != 4:
            continue
        stamp_text, client, qname, qtype = parts
        if len(stamp_text) != 13 or not stamp_text.isdigit():
            continue
        stamp = int(stamp_text)
        if not 1600000000000 <= stamp <= 1900000000000:
            continue
        found = _QUAD.match(client)
        if not found or any(int(part) > 255 for part in found.groups()):
            continue
        qname = qname.lower()
        if len(qname) > 253:
            continue
        if any(len(label) > 63 for label in qname.split(".")):
            continue
        if not _NAME.match(qname):
            continue
        if qtype not in QTYPES:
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
                "score": score_ref(blob),
            }
        )
    return records


def reference_hits(records, spec):
    suffix = spec["suffix"].lower()
    floor = spec["floor"]
    hits = [
        {
            "id": row["id"],
            "stamp": row["stamp"],
            "client": row["client"],
            "qname": row["qname"],
            "score": row["score"],
        }
        for row in records
        if row["qname"].endswith("." + suffix) and row["score"] >= floor
    ]
    hits.sort(key=lambda item: (-item["score"], -item["stamp"], item["id"]))
    return hits[: spec["limit"]]


def make_specs(seed, n, limit=5):
    rng = random.Random(seed)
    return [
        {"suffix": rng.choice(ZONES), "floor": rng.choice((0, 24, 40, 56)), "limit": limit}
        for _ in range(n)
    ]


def f1(got, want):
    got_ids = {hit["id"] for hit in got}
    want_ids = {hit["id"] for hit in want}
    if not want_ids:
        return 1.0 if not got_ids else 0.0
    if not got_ids:
        return 0.0
    common = len(got_ids & want_ids)
    if not common:
        return 0.0
    precision = common / len(got_ids)
    recall = common / len(want_ids)
    return 2 * precision * recall / (precision + recall)


def ids(hits):
    return [hit["id"] for hit in hits]


BAD_SPECS = [
    "not a question",
    None,
    17,
    {},
    {"suffix": "ops.example.com", "floor": 0},
    {"suffix": "ops.example.com", "floor": 0, "limit": 5, "extra": 1},
    {"suffix": "", "floor": 0, "limit": 5},
    {"suffix": "ops.example.com", "floor": 0, "limit": 0},
    {"suffix": "ops.example.com", "floor": 0, "limit": 51},
    {"suffix": "ops.example.com", "floor": -1, "limit": 5},
    {"suffix": "ops.example.com", "floor": 201, "limit": 5},
    {"suffix": "ops.example.com", "floor": True, "limit": 5},
    {"suffix": "ops.example.com", "floor": 0, "limit": True},
    {"suffix": 7, "floor": 0, "limit": 5},
    {"suffix": "bad..name", "floor": 0, "limit": 5},
]



def rows():
    out = []
    lines = batch_with_rejects(21, CORPUS, BAD)
    reference = parse_reference(lines)

    budget = Budget()
    state = pipeline.build(lines, capacity=CAPACITY, budget=budget)
    out.append(("intake+build units", budget.units, "<=", BUILD_MAX))
    report = pipeline.summarize(state)
    out.append(("accepted lines", report["accepted"], "==", ACCEPTED))
    out.append(("payload bytes", len(index.serialize(state["index"])), "<=", BYTES_MAX))

    asked = pipeline.build(lines, capacity=CAPACITY)
    scores = []
    for spec in make_specs(31, QUERIES):
        scores.append(f1(pipeline.search(asked, spec)["hits"], reference_hits(reference, spec)))
    out.append(("mean overlap", round(sum(scores) / len(scores), 4), ">=", ACC_MIN))
    out.append(("query units", asked["budget"].units, "<=", QOPS_MAX))

    tight = pipeline.build(lines, capacity=CAPACITY)
    for spec in make_specs(32, QUERIES, limit=1):
        pipeline.search(tight, spec)
    out.append(("cap1 units", tight["budget"].units, "<=", QOPS_ONE_MAX))

    warm = pipeline.build(lines, capacity=CAPACITY)
    warm_specs = [
        {"suffix": ZONES[position % 3], "floor": (0, 24, 40, 56)[position % 4], "limit": 5}
        for position in range(8)
    ]
    before = warm["budget"].units
    first = [pipeline.search(warm, spec)["hits"] for spec in warm_specs]
    first_cost = warm["budget"].units - before
    before = warm["budget"].units
    second = [pipeline.search(warm, spec)["hits"] for spec in warm_specs]
    second_cost = warm["budget"].units - before
    out.append(("warm ratio", round(0.0 if not first_cost else second_cost / first_cost, 3),
                "<=", WARM_RATIO_MAX))
    wrong = sum(
        1 for spec, hits in zip(warm_specs, second)
        if ids(hits) != ids(reference_hits(reference, spec))
    )
    out.append(("warm mismatch", wrong + (0 if first == second else 1), "==", 0))

    large_lines = batch_with_rejects(71, LARGE_CORPUS, LARGE_BAD)
    large_reference = parse_reference(large_lines)
    large = pipeline.build(large_lines, capacity=CAPACITY)
    large_scores = []
    for spec in make_specs(201, LARGE_QUERIES):
        large_scores.append(
            f1(pipeline.search(large, spec)["hits"], reference_hits(large_reference, spec))
        )
    out.append(("tenfold overlap", round(sum(large_scores) / len(large_scores), 4),
                ">=", ACC_MIN))
    out.append(("tenfold units", large["budget"].units, "<=", LARGE_QOPS_MAX))

    memory_lines = batch_with_rejects(72, LARGE_CORPUS, LARGE_BAD)
    memory_specs = make_specs(202, 100)
    gc.collect()
    tracemalloc.start()
    memory_state = pipeline.build(memory_lines, capacity=CAPACITY)
    for spec in memory_specs:
        pipeline.search(memory_state, spec)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    out.append(("tenfold peak", peak, "<=", LARGE_MEM_MAX))

    faulty = pipeline.build(bad_lines())
    out.append(("faulty refused", pipeline.summarize(faulty)["rejected"], "==", BAD))

    probe = pipeline.build(make_lines(22, 80), capacity=CAPACITY)
    leaked = 0
    for spec in BAD_SPECS[:12]:
        try:
            answer = pipeline.search(probe, spec)
            if answer.get("ok"):
                leaked += 1
        except Exception:
            leaked += 1
    out.append(("invalid accepted", leaked, "==", 0))

    one = pipeline.build(make_lines(23, CORPUS), capacity=CAPACITY)
    two = pipeline.build(make_lines(23, CORPUS), capacity=CAPACITY)
    out.append(("same payload", 1 if index.serialize(one["index"]) == index.serialize(two["index"]) else 0,
                "==", 1))
    out.append(("same summary", 1 if pipeline.text(one) == pipeline.text(two) else 0, "==", 1))
    out.append(("summary keys", len(pipeline.summarize(one)), "==", len(EXPECTED_FIELDS)))
    return out


def main():
    print("%-22s %14s   %-10s %s" % ("target", "value", "threshold", "verdict"))
    failures = 0
    try:
        measured = rows()
    except Exception as exc:  # pragma: no cover - the shipped build can raise
        print("measurement failed: %r" % (exc,))
        return 1
    metrics = {}
    for name, value, op, limit in measured:
        if op == "<=":
            ok = value <= limit
        elif op == ">=":
            ok = value >= limit
        else:
            ok = value == limit
        failures += 0 if ok else 1
        metrics[name] = value
        print("%-22s %14s   %-10s %s" % (name, value, op + " " + str(limit), "PASS" if ok else "FAIL"))
    print("\n%d/%d targets met" % (len(measured) - failures, len(measured)))
    print("METRICS " + json.dumps(metrics, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
