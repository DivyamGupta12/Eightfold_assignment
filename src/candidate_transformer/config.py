"""Runtime output config: parsing + validation of the config itself.

The config reshapes the *output* only. It is parsed into typed objects so the
projection layer can stay simple, and the config is validated up front so a bad
config fails loudly rather than producing a silently wrong projection.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

VALID_TYPES = {"string", "string[]", "number", "number[]", "boolean", "object", "object[]"}
VALID_ON_MISSING = {"null", "omit", "error"}


class ConfigError(ValueError):
    """Raised when the supplied output config is itself invalid."""


@dataclass
class FieldSpec:
    path: str               # output key
    from_path: str          # canonical path to read from
    type: str
    required: bool = False
    normalize: str | None = None


@dataclass
class OutputConfig:
    fields: list[FieldSpec] = field(default_factory=list)
    include_confidence: bool = True
    include_provenance: bool = False
    on_missing: str = "null"

    @property
    def is_default(self) -> bool:
        return not self.fields


def load_config(data: dict[str, Any] | None) -> OutputConfig:
    if data is None:
        return OutputConfig(fields=[])
    if not isinstance(data, dict):
        raise ConfigError("config must be a JSON object")

    on_missing = data.get("on_missing", "null")
    if on_missing not in VALID_ON_MISSING:
        raise ConfigError(
            f"on_missing must be one of {sorted(VALID_ON_MISSING)}, got {on_missing!r}"
        )

    specs: list[FieldSpec] = []
    for i, raw in enumerate(data.get("fields", []) or []):
        if not isinstance(raw, dict) or "path" not in raw:
            raise ConfigError(f"fields[{i}] must be an object with a 'path'")
        ftype = raw.get("type", "string")
        if ftype not in VALID_TYPES:
            raise ConfigError(
                f"fields[{i}].type must be one of {sorted(VALID_TYPES)}, got {ftype!r}"
            )
        specs.append(
            FieldSpec(
                path=raw["path"],
                from_path=raw.get("from", raw["path"]),
                type=ftype,
                required=bool(raw.get("required", False)),
                normalize=raw.get("normalize"),
            )
        )

    return OutputConfig(
        fields=specs,
        include_confidence=bool(data.get("include_confidence", True)),
        include_provenance=bool(data.get("include_provenance", False)),
        on_missing=on_missing,
    )


def load_config_file(path: str) -> OutputConfig:
    with open(path, encoding="utf-8") as fh:
        return load_config(json.load(fh))
