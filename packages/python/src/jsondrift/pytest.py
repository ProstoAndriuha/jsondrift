"""A pytest helper: assert that a response still matches the contract recorded from a baseline.

    from jsondrift.pytest import assert_no_drift

    RECORDED = {"id": 1, "name": "Alice", "email": "a@example.com"}

    def test_user_endpoint(client):
        assert_no_drift(baseline=RECORDED, response_json=client.get("/users/1").json())

A failure reads like the API change that broke the contract, not like two dicts to compare by
eye: one line per drifted path, with the kind of change and the severity it was given.
"""

from __future__ import annotations

from typing import Any, Sequence

from ._core import DriftChange, DriftReport, diff, diff_schema, infer_schema_from_samples


def _describe(change: DriftChange) -> str:
    expected = "-" if change.expected is None else change.expected
    actual = "-" if change.actual is None else change.actual
    line = f"  {change.path}: {change.kind} ({change.severity}) {expected} -> {actual}"
    if change.hint is not None:
        line += f" (hint: {change.hint})"
    return line


def _failure_message(report: DriftReport) -> str:
    summary = report.summary
    lines = [
        f"response drifted from its JSON contract: {summary.total} change(s), "
        f"{summary.breaking} breaking, {summary.warning} warning, {summary.non_breaking} non-breaking",
    ]
    lines.extend(_describe(change) for change in report.changes)
    return "\n".join(lines)


def assert_no_drift(
    baseline: Any = None,
    response_json: Any = None,
    *,
    schema: Any = None,
    samples: Sequence[Any] | None = None,
    ignore_paths: Sequence[str] = (),
    strict_numbers: bool = False,
    check_formats: bool = False,
    ignore_empty_arrays: bool = True,
    allow_extra_fields: bool = True,
    detect_renames: bool = False,
    allow_warnings: bool = False,
) -> DriftReport:
    """Assert that ``response_json`` still fits ``baseline`` (one sample payload), ``samples``
    (several samples, merged into one contract) or ``schema`` (a recorded SchemaNode).

    Pass exactly one of ``baseline``, ``samples`` and ``schema``. ``allow_warnings=True`` fails
    only on breaking changes. The report is returned, so a test can assert on it further.
    """
    given = [baseline is not None, samples is not None, schema is not None]
    if sum(given) != 1:
        raise ValueError(
            "pass exactly one of baseline= (one sample payload), samples= (several) "
            "or schema= (a recorded SchemaNode)"
        )
    options: dict[str, Any] = {
        "ignore_paths": list(ignore_paths),
        "strict_numbers": strict_numbers,
        "check_formats": check_formats,
        "ignore_empty_arrays": ignore_empty_arrays,
        "allow_extra_fields": allow_extra_fields,
        "detect_renames": detect_renames,
    }
    if schema is not None:
        report = diff_schema(schema, response_json, **options)
    elif samples is not None:
        recorded = infer_schema_from_samples(list(samples), strict_numbers=strict_numbers,
                                             check_formats=check_formats)
        report = diff_schema(recorded, response_json, **options)
    else:
        report = diff(baseline, response_json, **options)
    if any(not allow_warnings or change.severity == "breaking" for change in report.changes):
        raise AssertionError(_failure_message(report))
    return report
