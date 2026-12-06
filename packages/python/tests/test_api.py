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
