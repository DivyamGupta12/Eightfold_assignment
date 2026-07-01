"""Command-line surface.

Point it at one or more sources + an optional output config; it prints the
projected, schema-validated profiles as JSON.

Examples
--------
    candidate-transformer \
        --csv data/sample/recruiter.csv \
        --linkedin data/sample/linkedin \
        --notes data/sample/notes \
        --config configs/default.json

    candidate-transformer --csv data/sample/recruiter.csv \
        --config configs/custom_minimal.json --pretty
"""

from __future__ import annotations

import argparse
import json
import sys

from .config import ConfigError, OutputConfig, load_config_file
from .models import SourceType
from .pipeline import PipelineResult, SourceInput, run_pipeline


def _build_inputs(args) -> list[SourceInput]:
    inputs = []
    if args.csv:
        inputs.append(SourceInput(SourceType.RECRUITER_CSV, args.csv))
    if args.linkedin:
        inputs.append(SourceInput(SourceType.LINKEDIN, args.linkedin))
    if args.notes:
        inputs.append(SourceInput(SourceType.RECRUITER_NOTES, args.notes))
    return inputs


def _emit(result: PipelineResult, args) -> None:
    if args.canonical:
        payload = [c.profile.to_canonical_dict() for c in result.candidates]
    else:
        payload = [c.output for c in result.candidates]

    text = json.dumps(payload, indent=2 if args.pretty else None, ensure_ascii=False)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print(f"wrote {len(payload)} profile(s) -> {args.output}", file=sys.stderr)
    else:
        print(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="candidate-transformer",
        description="Multi-source candidate data transformer.",
    )
    parser.add_argument("--csv", help="recruiter CSV file")
    parser.add_argument("--linkedin", help="LinkedIn export JSON file or directory")
    parser.add_argument("--notes", help="recruiter notes .txt file or directory")
    parser.add_argument("--config", help="output config JSON (default: full canonical)")
    parser.add_argument("--output", help="write JSON here instead of stdout")
    parser.add_argument("--canonical", action="store_true",
                        help="emit the full canonical record (ignores projection)")
    parser.add_argument("--pretty", action="store_true", help="pretty-print JSON")
    parser.add_argument("--quiet", action="store_true", help="suppress error/info logs")
    args = parser.parse_args(argv)

    inputs = _build_inputs(args)
    if not inputs:
        parser.error("provide at least one of --csv / --linkedin / --notes")

    try:
        config = load_config_file(args.config) if args.config else OutputConfig(fields=[])
    except (ConfigError, OSError, json.JSONDecodeError) as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2

    try:
        result = run_pipeline(inputs, config)
    except Exception as exc:  # noqa: BLE001 - surface as clean CLI error
        print(f"pipeline error: {exc}", file=sys.stderr)
        return 1

    _emit(result, args)

    if not args.quiet:
        for err in result.source_errors:
            print(f"[source-error] {err.source_label} @ {err.stage}: {err.message}",
                  file=sys.stderr)
        for cand in result.candidates:
            for verr in cand.validation_errors:
                print(f"[validation] {cand.profile.candidate_id}: {verr}", file=sys.stderr)

    # Non-zero exit if any profile failed schema validation.
    if any(c.validation_errors for c in result.candidates):
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
