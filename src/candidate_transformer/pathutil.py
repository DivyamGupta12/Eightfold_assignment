"""Tiny path resolver for canonical paths used by the projection layer.

Supports dotted keys, integer indices, and the ``[]`` wildcard:

* ``location.country``      -> nested key
* ``emails[0]``             -> list index
* ``skills[].name``         -> map over a list, collecting ``.name`` of each

Returns ``(found, value)``. ``found`` is False when any segment cannot be
resolved, which lets the projection layer apply the ``on_missing`` policy.
"""

from __future__ import annotations

import re

_SEG = re.compile(r"^([A-Za-z0-9_]+)(\[\d+\]|\[\])?$")


def _tokenize(path: str):
    tokens = []
    for part in path.split("."):
        m = _SEG.match(part)
        if not m:
            raise ValueError(f"invalid path segment: {part!r} in {path!r}")
        key, bracket = m.group(1), m.group(2)
        if bracket is None:
            tokens.append((key, None))
        elif bracket == "[]":
            tokens.append((key, "wild"))
        else:
            tokens.append((key, int(bracket[1:-1])))
    return tokens


def _resolve(obj, tokens):
    if not tokens:
        return True, obj
    (key, idx), rest = tokens[0], tokens[1:]
    if not isinstance(obj, dict) or key not in obj:
        return False, None
    val = obj[key]

    if idx is None:
        return _resolve(val, rest)
    if idx == "wild":
        if not isinstance(val, list):
            return False, None
        out = []
        for item in val:
            found, v = _resolve(item, rest)
            if found and v is not None:
                out.append(v)
        return True, out
    # integer index
    if not isinstance(val, list) or idx >= len(val):
        return False, None
    return _resolve(val[idx], rest)


def resolve_path(obj, path: str):
    return _resolve(obj, _tokenize(path))
