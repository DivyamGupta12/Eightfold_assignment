"""Validation.

We validate the *projected* output against a JSON Schema built from the
**requested** shape — not the canonical shape. The contract is: "you get exactly
what you asked for, or a clear error." For the default config we validate against
the fixed canonical schema.
"""

from __future__ import annotations

from typing import Any

import jsonschema

from .config import OutputConfig

_TYPE_MAP = {
    "string": {"type": "string"},
    "string[]": {"type": "array", "items": {"type": "string"}},
    "number": {"type": "number"},
    "number[]": {"type": "array", "items": {"type": "number"}},
    "boolean": {"type": "boolean"},
    "object": {"type": "object"},
    "object[]": {"type": "array", "items": {"type": "object"}},
}


def _nullable(schema: dict) -> dict:
    """Allow null in addition to the declared type."""
    base = schema.get("type")
    if isinstance(base, str):
        return {**schema, "type": [base, "null"]}
    return schema


def _canonical_schema(config: OutputConfig) -> dict:
    """Fixed JSON schema for the full canonical profile (default config)."""
    props: dict[str, Any] = {
        "candidate_id": {"type": ["string", "null"]},
        "full_name": {"type": ["string", "null"]},
        "emails": {"type": "array", "items": {"type": "string"}},
        "phones": {"type": "array", "items": {"type": "string"}},
        "location": {"type": "object"},
        "links": {"type": "object"},
        "headline": {"type": ["string", "null"]},
        "years_experience": {"type": ["number", "null"]},
        "skills": {"type": "array", "items": {"type": "object"}},
        "experience": {"type": "array", "items": {"type": "object"}},
        "education": {"type": "array", "items": {"type": "object"}},
    }
    if config.include_confidence:
        props["overall_confidence"] = {"type": "number"}
    if config.include_provenance:
        props["provenance"] = {"type": "array", "items": {"type": "object"}}
    return {
        "type": "object",
        "properties": props,
        "required": ["full_name", "emails"],
        "additionalProperties": True,
    }


def build_schema(config: OutputConfig) -> dict:
    if config.is_default:
        return _canonical_schema(config)

    props: dict[str, Any] = {}
    required: list[str] = []
    for spec in config.fields:
        base = _TYPE_MAP.get(spec.type, {"type": "string"})
        if spec.required:
            props[spec.path] = base
            required.append(spec.path)
        else:
            # Non-required fields may be null (on_missing=null) or absent (omit).
            props[spec.path] = _nullable(dict(base))

    if config.include_confidence:
        props["overall_confidence"] = {"type": "number"}
    if config.include_provenance:
        props["provenance"] = {"type": "array"}

    return {
        "type": "object",
        "properties": props,
        "required": required,
        "additionalProperties": True,
    }


def validate_output(output: dict, config: OutputConfig) -> list[str]:
    """Return a list of human-readable validation errors (empty = valid)."""
    schema = build_schema(config)
    validator = jsonschema.Draft202012Validator(schema)
    errors = []
    for err in sorted(validator.iter_errors(output), key=lambda e: list(e.path)):
        loc = "/".join(str(p) for p in err.path) or "<root>"
        errors.append(f"{loc}: {err.message}")
    return errors
