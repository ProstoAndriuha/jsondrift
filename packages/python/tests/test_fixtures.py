import json
from pathlib import Path
from typing import Any

import pytest

from jsondrift import diff, diff_schema, format_report, infer_schema_from_samples

FIXTURES_DIR = Path(__file__).resolve().parents[3] / "fixtures"


def _load_cases(filename: str) -> list[dict[str, Any]]:
    return json.loads((FIXTURES_DIR / filename).read_text(encoding="utf-8"))


ALL_CASES = [
    pytest.param(case, id=f"{fname}:{case['name']}")
    for fname in ("basic.json", "edge_cases.json")
    for case in _load_cases(fname)
]


@pytest.mark.parametrize("case", ALL_CASES)
def test_shared_fixture(case: dict[str, Any]) -> None:
    opts = case.get("options", {})
    strict_numbers = opts.get("strict_numbers", False)
    check_formats = opts.get("check_formats", False)
    ignore_paths = opts.get("ignore_paths", ())
    ignore_empty_arrays = opts.get("ignore_empty_arrays", True)
    allow_extra_fields = opts.get("allow_extra_fields", True)

    if "samples" in case:
        schema = infer_schema_from_samples(
            case["samples"],
            strict_numbers=strict_numbers,
            check_formats=check_formats,
        )
        report = diff_schema(
            schema,
            case["candidate"],
            ignore_paths=ignore_paths,
            strict_numbers=strict_numbers,
            check_formats=check_formats,
            ignore_empty_arrays=ignore_empty_arrays,
            allow_extra_fields=allow_extra_fields,
        )
    else:
        report = diff(
            case["baseline"],
            case["candidate"],
            ignore_paths=ignore_paths,
            strict_numbers=strict_numbers,
            check_formats=check_formats,
            ignore_empty_arrays=ignore_empty_arrays,
            allow_extra_fields=allow_extra_fields,
        )

    assert report.to_dict() == case["expected"]
    if "github" in case:
        assert format_report(report, "github") == case["github"]
