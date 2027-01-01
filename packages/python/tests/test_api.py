import json
import math

import pytest

from jsondrift import (
    diff,
    diff_schema,
    format_report,
    infer_schema,
    infer_schema_from_samples,
)


def test_validation_non_finite_numbers() -> None:
    for bad in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError):
            infer_schema(bad)
        with pytest.raises(ValueError):
            diff({"a": 1}, {"a": bad})


def test_validation_non_json_values() -> None:
    for bad in ({1, 2}, b"abc", (1, 2), {1: "a"}):
        with pytest.raises(ValueError):
            infer_schema(bad)


def test_validation_empty_samples() -> None:
    with pytest.raises(ValueError):
        infer_schema_from_samples([])


def test_validation_invalid_schema_and_format() -> None:
    with pytest.raises(ValueError):
        diff_schema({"bad": True}, {})  # type: ignore[arg-type]

    report = diff({"a": 1}, {"a": 1})
    with pytest.raises(ValueError):
        format_report(report, "xml")  # type: ignore[arg-type]


def test_format_report_outputs() -> None:
    clean = diff({"a": 1}, {"a": 2})
    assert format_report(clean, "text") == "No schema drift detected."
    assert format_report(clean, "markdown") == "### JSON Drift Report\n\nNo schema drift detected."
    assert json.loads(format_report(clean, "json")) == clean.to_dict()

    drifted = diff({"a|b": 1, "c": "x"}, {"a|b": "1"})
    text = format_report(drifted, "text")
    assert "Schema drift detected: 2 change(s) (2 breaking, 0 warning, 0 non-breaking)" in text
    assert "[BREAKING] type_changed:" in text
    assert "[BREAKING] field_removed:" in text

    md = format_report(drifted, "markdown")
    assert "| Severity | Kind | Path | Message |" in md
    assert "a\\|b" in md
    assert json.loads(format_report(drifted, "json")) == drifted.to_dict()


def test_ignore_empty_path_pattern_raises() -> None:
    with pytest.raises(ValueError):
        diff({"a": 1}, {"a": 2}, ignore_paths=[""])


def test_detect_renames_opt_in_hints() -> None:
    # Default off: no hint field in serialized output
    default_report = diff({"price": 100.5}, {"pricex": 101.0})
    assert default_report.has_breaking is True
    assert all(c.hint is None for c in default_report.changes)
    assert all("hint" not in c for c in default_report.to_dict()["changes"])

    # Opt-in on: keeps field_removed + field_added and adds advisory hint
    report = diff({"price": 100.5}, {"pricex": 101.0}, detect_renames=True)
    assert report.has_breaking is True
    assert report.summary.total == 2
    assert report.summary.breaking == 1
    assert report.summary.non_breaking == 1
    expected_hint = "possible rename: $.price -> $.pricex"
    assert [c.kind for c in report.changes] == ["field_removed", "field_added"]
    assert all(c.hint == expected_hint for c in report.changes)

    text = format_report(report, "text")
    assert f"(hint: {expected_hint})" in text
    md = format_report(report, "markdown")
    assert f"*(hint: {expected_hint})*" in md
    parsed = json.loads(format_report(report, "json"))
    assert all(c["hint"] == expected_hint for c in parsed["changes"])


def test_detect_renames_filters_mismatches() -> None:
    # Different type: no hint
    r_type = diff({"price": 100}, {"pricex": "100"}, detect_renames=True)
    assert all(c.hint is None for c in r_type.changes)

    # Different parent: no hint
    r_parent = diff({"a": {"price": 1}}, {"a": {}, "pricex": 1}, detect_renames=True)
    assert all(c.hint is None for c in r_parent.changes)

    # Low similarity (user_id vs item_id = 4/7 = 0.571 < 0.6): no hint
    r_low = diff({"user_id": 1}, {"item_id": 1}, detect_renames=True)
    assert all(c.hint is None for c in r_low.changes)

    # Nested object rename hint
    r_nested = diff({"quote": {"price": 1.5}}, {"quote": {"pricex": 2.5}}, detect_renames=True)
    assert all(c.hint == "possible rename: $.quote.price -> $.quote.pricex" for c in r_nested.changes)
