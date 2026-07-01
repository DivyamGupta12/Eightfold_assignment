"""Identity resolution.

Clusters claims (grouped by their originating source *record*) into candidates
using tiered match keys:

* **Strong** (merge on any single match): explicit ``candidate_id``, a shared
  normalized email, or a shared linkedin/github URL.
* **Weak** (requires corroboration): same normalized full name AND a shared
  phone OR location-city OR employer. Name alone never merges two records.

Implemented as union-find over record ids. Deterministic: records are processed
in sorted order, so the same inputs always yield the same clusters.
"""

from __future__ import annotations

from collections import defaultdict

from .models import Claim
from .normalize.names import name_match_key


class _UnionFind:
    def __init__(self, items):
        self.parent = {i: i for i in items}

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            # Deterministic: smaller id becomes root.
            lo, hi = sorted((ra, rb))
            self.parent[hi] = lo


def _record_signatures(claims: list[Claim]):
    """Per record id, collect strong + weak identity signals."""
    strong = defaultdict(set)  # record_id -> {("cid", v), ("email", v), ("url", v)}
    name = {}                  # record_id -> name_match_key
    weak = defaultdict(set)    # record_id -> {("phone", v), ("city", v), ("company", v)}

    for c in claims:
        rid = c.source.id
        if c.quarantined:
            continue
        if c.field_path == "candidate_id" and c.value:
            strong[rid].add(("cid", str(c.value).lower()))
        elif c.field_path == "emails" and c.value:
            strong[rid].add(("email", c.value))
        elif c.field_path in ("links.linkedin", "links.github") and c.value:
            strong[rid].add(("url", str(c.value).rstrip("/").lower()))
        elif c.field_path == "full_name" and c.value:
            name[rid] = name_match_key(c.value)
        elif c.field_path == "phones" and c.value:
            weak[rid].add(("phone", c.value))
        elif c.field_path == "location.city" and c.value:
            weak[rid].add(("city", str(c.value).lower()))
        elif c.field_path == "experience" and isinstance(c.value, dict) and c.value.get("company"):
            weak[rid].add(("company", str(c.value["company"]).lower()))

    return strong, name, weak


def cluster_claims(claims: list[Claim]) -> list[list[Claim]]:
    record_ids = sorted({c.source.id for c in claims})
    if not record_ids:
        return []

    strong, name, weak = _record_signatures(claims)
    uf = _UnionFind(record_ids)

    # Strong keys: any shared strong signal merges records.
    key_to_records = defaultdict(list)
    for rid in record_ids:
        for key in strong[rid]:
            key_to_records[key].append(rid)
    for recs in key_to_records.values():
        for other in recs[1:]:
            uf.union(recs[0], other)

    # Weak keys: same name + at least one shared weak signal.
    for i, a in enumerate(record_ids):
        for b in record_ids[i + 1:]:
            if uf.find(a) == uf.find(b):
                continue
            if name.get(a) and name.get(a) == name.get(b) and (weak[a] & weak[b]):
                uf.union(a, b)

    # Gather clusters, preserving deterministic order.
    clusters = defaultdict(list)
    for c in claims:
        clusters[uf.find(c.source.id)].append(c)
    return [clusters[root] for root in sorted(clusters)]
