# Multi-Source Candidate Data Transformer

Turns messy, conflicting candidate data from many sources into **one clean,
canonical profile per candidate** — normalized, deduplicated across sources, and
carrying a full record of *where each value came from* and *how confident* we are
in it.

Guiding principle: **wrong-but-confident is worse than honestly-empty.** A value
that cannot be normalized is quarantined and becomes `null`; it is never guessed
or invented.

---

## The core idea: everything is a `Claim`

Sources never write into the profile directly. Each source emits atomic, immutable
**claims**, and the canonical profile is *derived* from claims by deterministic
reconciliation:

```
Claim = { field_path, value, source, method, evidence, extractor_conf }
```

This single decision gives us:

- **Provenance for free** — a claim *is* a provenance record.
- **Confidence as evidence** — confidence is a property of the claims behind a value.
- **A clean separation** between *what we were told* (claims), *what we believe*
  (canonical record), and *what we expose* (projection).

## Pipeline (8 stages, 3 trust zones)

```
Zone A  per source     1 ingest   ->  2 extract   ->  3 normalize
Zone B  cross-source   4 resolve  ->  5 reconcile ->  6 score -> 7 assemble
Zone C  per request    8 project  +  validate
```

Zones A and B never know the output config exists — the canonical record is always
complete. The config acts **only** in Zone C. That is what makes "reshape the
output with no code changes" true.

| Stage | What it does |
|------|--------------|
| **Ingest** | Transport only (read CSV / JSON / txt). Each source wrapped in a failure boundary — one bad source can't crash the run. |
| **Extract** | Source -> `Claim`s. Unstructured prose must cite an evidence span (anti-hallucination). |
| **Normalize** | Per-claim canonicalization. Failures are *quarantined*, never coerced. |
| **Resolve** | Cluster claims into candidates via tiered match keys. |
| **Reconcile** | Group claims by field; pick winners / dedup lists. |
| **Score** | Per-claim -> per-field -> overall confidence, all explainable. |
| **Assemble** | Build the complete canonical record + provenance. |
| **Project + Validate** | Apply the runtime config, then validate against the *requested* schema. |

## Sources implemented (3)

| Source | Group | Method | Notes |
|--------|-------|--------|-------|
| **Recruiter CSV** | structured | `structured_field` | one row per candidate |
| **LinkedIn export (JSON)** | semi-structured | `api` | field names differ from ours (`fullName`, `positions`, ...) — exercises field remapping. Treated as an export file (live scraping is non-deterministic + against ToS). |
| **Recruiter notes (.txt)** | unstructured | `regex` / `heuristic_span` | free text; every claim cites its source span |

Adding a source = one adapter + one extractor + one trust weight. Nothing else changes.

## Normalized formats

| Field | Canonical form | Rule |
|------|----------------|------|
| Phones | E.164 (`+14156260132`) | region hint from the record's country; unparseable -> quarantine |
| Dates | `YYYY-MM` | "Present" -> `null`; year-only stays `YYYY` (no fabricated month) |
| Country | ISO-3166 alpha-2 | alias table + `pycountry`; unknown -> `null` |
| Emails | lowercased, validated | invalid -> quarantine |
| Skills | canonical name | alias map (`JS`->`JavaScript`); unknown kept verbatim at lower confidence |

## Merge / conflict-resolution policy

**Match keys (identity resolution):**
1. Strong (any one merges): explicit `candidate_id`, shared email, shared linkedin/github URL.
2. Weak (needs corroboration): same normalized name **and** a shared phone / city / employer. Name alone never merges.

**Picking a winner (scalars), deterministic tiebreak:**
source-type trust -> recency (`ingested_at`) -> stable value hash.
Losing values are kept in provenance (`won: false`) so conflicts are always visible.

**List fields** (emails, phones, skills, experience, education) are dedup + union.

**Confidence:** `extractor_conf x method_weight x source_trust`, boosted by
corroboration and **discounted when high-trust sources disagree** (the
wrong-but-confident guardrail). Overall confidence is coverage-weighted across all
important fields, so sparse profiles honestly score low.

## Configurable output (the twist)

The runtime config reshapes the output only. Example (`configs/custom_minimal.json`):

```json
{
  "fields": [
    {"path": "full_name", "type": "string", "required": true},
    {"path": "primary_email", "from": "emails[0]", "type": "string", "required": true},
    {"path": "phone", "from": "phones[0]", "type": "string", "normalize": "E164"},
    {"path": "country", "from": "location.country", "type": "string", "normalize": "country_iso2"},
    {"path": "skills", "from": "skills[].name", "type": "string[]", "normalize": "canonical"}
  ],
  "include_confidence": true,
  "include_provenance": false,
  "on_missing": "null"
}
```

The config can: select a subset of fields, remap from a canonical `from` path
(supports `emails[0]`, `skills[].name`), set per-field normalization, toggle
confidence/provenance, and choose `on_missing` = `null` | `omit` | `error`. The
projected object is validated against a schema **built from the config itself**.

---

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run (CLI)

```bash
# Default canonical output (with provenance + confidence)
PYTHONPATH=src python -m candidate_transformer.cli \
  --csv data/sample/recruiter.csv \
  --linkedin data/sample/linkedin \
  --notes data/sample/notes \
  --config configs/default.json --pretty

# Custom projection (subset + remap + normalize)
PYTHONPATH=src python -m candidate_transformer.cli \
  --csv data/sample/recruiter.csv --linkedin data/sample/linkedin --notes data/sample/notes \
  --config configs/custom_minimal.json --pretty

# Strict mode: on_missing="error" fails just the incomplete profiles (exit 3)
PYTHONPATH=src python -m candidate_transformer.cli \
  --csv data/sample/recruiter.csv --linkedin data/sample/linkedin --notes data/sample/notes \
  --config configs/custom_strict.json --pretty
```

Flags: `--canonical` (emit the full internal record), `--output FILE`, `--quiet`.
Source errors and validation issues are printed to stderr; exit code is non-zero if
any profile fails validation.

## Run (UI)

```bash
pip install streamlit
streamlit run app/streamlit_app.py
```

Pick sample/uploaded sources, choose or edit a config, and inspect each profile's
projected output, provenance table, and quarantined claims.

## Produced output

Committed under `output/`:
- `output/sample_default.json` — full canonical profiles
- `output/sample_custom_minimal.json` — custom projection

## Tests

```bash
pytest -q
```

Covers normalization edge cases, the path resolver, projection + validation
(`on_missing` modes), and an end-to-end gold-style comparison over the sample inputs
(determinism, cross-source merge without an id, garbage-phone quarantine, high-trust
conflict bookkeeping, broken-source robustness, malformed-date degradation).

---

## Edge cases handled

1. **Two high-trust sources conflict** (CSV vs LinkedIn headline) — winner by policy, loser kept in provenance, field confidence penalized.
2. **Garbage / malformed input** (`N/A` phone, broken JSON file, empty CSV row) — quarantined / skipped, never crashes, never invented. The empty row is dropped with a transparent note.
3. **Hallucination guard** — notes claims require an evidence span.
4. **Skill alias explosion** (`JS`, `node`, `reactjs`) — canonicalized and deduped.
5. **Merge without a shared id** (Grace: LinkedIn + notes) — resolved via shared email/name.
6. **`on_missing: "error"`** — fails the specific profile with the exact missing path, others still succeed.

## Deliberately out of scope (time-boxed)

- Real PDF/DOCX resume parsing and live LinkedIn scraping (treated as fixtures; additive thanks to the adapter boundary).
- ML / embedding-based entity resolution and fuzzy skill matching (kept deterministic + explainable).
- Multilingual / timezone-aware normalization; persistence and incremental re-ingest (pipeline is stateless per run).

## Assumptions

- LinkedIn data arrives as an exported JSON file/array, not a live scrape.
- A graduation/`end_year` outside 1900–2100 is treated as invalid.
- Determinism is guaranteed: every ordering has a final stable tiebreak.
