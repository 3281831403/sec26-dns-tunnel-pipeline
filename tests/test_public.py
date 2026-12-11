"""Public checks for the resolver triage batch.

The batch below is generated deterministically, so a failure is reproducible.
Nothing here measures a budget; it pins the contract the counted targets rest
on: what a batch reports about itself, what a hit looks like, how the floor
narrows a bucket, and that a broken line never reaches the payload.
"""

from __future__ import annotations

import json
import random
import re

from dnstun import pipeline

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



def test_batch_reports_clean_and_broken_lines():
    lines = make_lines(11, 46) + bad_lines()
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["accepted"] == 46
    assert report["rejected"] == 16
    assert report["records"] == 46
    assert sum(report["reject_reasons"].values()) == 16


def test_hit_shape_and_ranking():
    lines = make_lines(12, 120)
    state = pipeline.build(lines)
    spec = {"suffix": ZONES[0], "floor": 0, "limit": 5}
    answer = pipeline.search(state, spec)
    assert answer["ok"] is True
    hits = answer["hits"]
    assert isinstance(hits, list)
    assert len(hits) == 5
    for hit in hits:
        assert set(hit) == {"id", "stamp", "client", "qname", "score"}
        assert isinstance(hit["id"], int) and not isinstance(hit["id"], bool)
        assert isinstance(hit["stamp"], int)
        assert isinstance(hit["score"], int)
        assert hit["qname"].endswith(spec["suffix"])
    order = [(-hit["score"], -hit["stamp"], hit["id"]) for hit in hits]
    assert order == sorted(order)


def test_floor_narrows_the_bucket():
    lines = make_lines(13, 160)
    reference = parse_reference(lines)
    state = pipeline.build(lines)
    spec = {"suffix": ZONES[1], "floor": 56, "limit": 8}
    got = [hit["id"] for hit in pipeline.search(state, spec)["hits"]]
    want = [hit["id"] for hit in reference_hits(reference, spec)]
    assert got == want
    assert all(hit["score"] >= 56 for hit in pipeline.search(state, spec)["hits"])


def test_broken_lines_stay_out_of_the_payload():
    good = make_lines(14, 24)
    lines = good[:12] + bad_lines() + good[12:]
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["accepted"] == 24
    assert report["rejected"] == 16
    assert report["records"] == 24


def test_summary_column_set():
    lines = make_lines(15, 40)
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert set(report) == EXPECTED_FIELDS
    assert report["version"] == "1"
    assert report["accepted"] == 40
    assert isinstance(report["top_zones"], list)
    assert len(report["top_zones"]) <= 3
    rendered = pipeline.text(state)
    assert json.loads(rendered)["accepted"] == 40
