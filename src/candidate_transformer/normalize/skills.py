"""Skill canonicalization.

Maps noisy skill strings ("JS", "node", "reactjs") to canonical names via an
alias table. Unknown skills are *not* dropped: they are title-cased and kept
verbatim (the extractor assigns them lower confidence). This honors "unknown
values become null, never invented" while still preserving real signal.
"""

from __future__ import annotations

import re

from . import NormResult

_WS = re.compile(r"\s+")

# Canonical name -> set of aliases (lowercased). Small but representative.
_CANON = {
    "JavaScript": {"js", "javascript", "java script", "ecmascript"},
    "TypeScript": {"ts", "typescript"},
    "Node.js": {"node", "nodejs", "node.js", "node js"},
    "Python": {"python", "py", "python3"},
    "Java": {"java"},
    "C++": {"c++", "cpp", "cplusplus"},
    "C": {"c"},
    "Go": {"go", "golang"},
    "Rust": {"rust"},
    "React": {"react", "reactjs", "react.js"},
    "Angular": {"angular", "angularjs"},
    "Vue.js": {"vue", "vuejs", "vue.js"},
    "PostgreSQL": {"postgres", "postgresql", "psql"},
    "MySQL": {"mysql"},
    "MongoDB": {"mongo", "mongodb"},
    "Docker": {"docker"},
    "Kubernetes": {"k8s", "kubernetes", "kube"},
    "AWS": {"aws", "amazon web services"},
    "GCP": {"gcp", "google cloud", "google cloud platform"},
    "Azure": {"azure", "microsoft azure"},
    "Machine Learning": {"ml", "machine learning"},
    "Deep Learning": {"dl", "deep learning"},
    "SQL": {"sql"},
    "Git": {"git"},
    "Django": {"django"},
    "Flask": {"flask"},
    "TensorFlow": {"tensorflow", "tf"},
    "PyTorch": {"pytorch", "torch"},
}

# Flatten to alias -> canonical for O(1) lookup.
_ALIAS_TO_CANON: dict[str, str] = {}
for canon, aliases in _CANON.items():
    _ALIAS_TO_CANON[canon.lower()] = canon
    for alias in aliases:
        _ALIAS_TO_CANON[alias] = canon


def canonicalize_skill(value, *_args) -> NormResult:
    """Return ``(canonical_name, known)``-style result.

    Always ``ok=True`` for any non-empty string (skills are kept, not dropped),
    but the value is the canonical form when known. Whether it was a known alias
    is encoded in ``reason`` ("known" / "unknown") so the extractor can adjust
    confidence.
    """
    if value is None:
        return NormResult.bad("empty skill")
    text = _WS.sub(" ", str(value).strip())
    if not text:
        return NormResult.bad("empty skill")

    key = text.lower()
    if key in _ALIAS_TO_CANON:
        return NormResult(ok=True, value=_ALIAS_TO_CANON[key], reason="known")

    # Unknown skill: keep it, title-cased, but flag as unknown for confidence.
    return NormResult(ok=True, value=text.title(), reason="unknown")
