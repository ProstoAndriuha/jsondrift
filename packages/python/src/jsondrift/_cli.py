from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

from ._core import DriftReport, diff, diff_schema, format_report, infer_schema_from_samples


def _load_json(path_str: str) -> Any:
    if path_str == "-":
        return json.load(sys.stdin)
    return json.loads(Path(path_str).read_text(encoding="utf-8"))


def _should_fail(report: DriftReport, fail_on: str) -> bool:
    if fail_on == "none":
        return False
    if fail_on == "breaking":
        return report.has_breaking
    if fail_on == "warning":
        return report.summary.breaking > 0 or report.summary.warning > 0
    if fail_on == "any":
        return report.has_drift
    raise ValueError(f"Invalid --fail-on value: {fail_on!r}")


def _add_quiet_flag(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-q", "--quiet", action="store_true", help="Suppress normal output; still show errors")


def _add_common_diff_flags(parser: argparse.ArgumentParser) -> None:
    _add_quiet_flag(parser)
    parser.add_argument("--ignore", action="append", default=[], dest="ignore_paths", help="JSON path pattern to ignore (repeatable)")
    parser.add_argument("--strict-numbers", action="store_true", help="Distinguish integer from number")
    parser.add_argument("--check-formats", action="store_true", help="Detect string formats (uuid, iso-datetime, iso-date, uri, email)")
    parser.add_argument("--no-ignore-empty-arrays", action="store_true", help="Report when arrays become empty or populated")
    parser.add_argument("--disallow-extra-fields", action="store_true", help="Treat newly added fields as breaking")
    parser.add_argument("--detect-renames", action="store_true", help="Add advisory possible-rename hints for similar removed/added fields")
    parser.add_argument(
        "--fail-on",
        choices=("breaking", "warning", "any", "none"),
        default="breaking",
        help="Exit with code 1 when matching drift is detected (default: breaking)",
    )
    parser.add_argument(
        "--format",
        choices=("text", "markdown", "json", "github"),
        default="text",
        dest="output_format",
        help="Report output format (default: text)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jsondrift", description="JSON schema inference and API contract drift detector")
    sub = parser.add_subparsers(dest="command", required=True)

    p_diff = sub.add_parser("diff", help="Compare baseline JSON against candidate JSON")
    p_diff.add_argument("baseline", help="Path to baseline JSON file (or '-' for stdin)")
    p_diff.add_argument("candidate", help="Path to candidate JSON file (or '-' for stdin)")
    _add_common_diff_flags(p_diff)

    p_infer = sub.add_parser("infer", help="Infer a SchemaNode JSON from one or more JSON sample files")
    p_infer.add_argument("samples", nargs="+", help="Paths to JSON sample files")
    p_infer.add_argument("--strict-numbers", action="store_true", help="Distinguish integer from number")
    p_infer.add_argument("--check-formats", action="store_true", help="Detect string formats")
    _add_quiet_flag(p_infer)

    p_check = sub.add_parser("check", help="Validate candidate JSON against a saved SchemaNode JSON file")
    p_check.add_argument("schema", help="Path to schema JSON file")
    p_check.add_argument("candidate", help="Path to candidate JSON file (or '-' for stdin)")
    _add_common_diff_flags(p_check)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        if args.command == "infer":
            loaded_samples = [_load_json(p) for p in args.samples]
            schema = infer_schema_from_samples(
                loaded_samples,
                strict_numbers=args.strict_numbers,
                check_formats=args.check_formats,
            )
            if not args.quiet:
                print(json.dumps(schema, indent=2, ensure_ascii=False))
            return 0

        if args.command == "diff":
            baseline = _load_json(args.baseline)
            candidate = _load_json(args.candidate)
            report = diff(
                baseline,
                candidate,
                ignore_paths=args.ignore_paths,
                strict_numbers=args.strict_numbers,
                check_formats=args.check_formats,
                ignore_empty_arrays=not args.no_ignore_empty_arrays,
                allow_extra_fields=not args.disallow_extra_fields,
                detect_renames=args.detect_renames,
            )
        else:
            schema = _load_json(args.schema)
            candidate = _load_json(args.candidate)
            report = diff_schema(
                schema,
                candidate,
                ignore_paths=args.ignore_paths,
                strict_numbers=args.strict_numbers,
                check_formats=args.check_formats,
                ignore_empty_arrays=not args.no_ignore_empty_arrays,
                allow_extra_fields=not args.disallow_extra_fields,
                detect_renames=args.detect_renames,
            )

        if not args.quiet:
            print(format_report(report, args.output_format))
        return 1 if _should_fail(report, args.fail_on) else 0
    except (OSError, ValueError) as exc:
        print(f"jsondrift error: {exc}", file=sys.stderr)
        return 2
