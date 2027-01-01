import json
from pathlib import Path
from typing import Any

import pytest

from jsondrift import diff, diff_schema, infer_schema_from_samples, to_openapi_components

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


@pytest.mark.parametrize("case", _load_cases("openapi.json"), ids=lambda c: c["name"])
def test_openapi_components(case: dict[str, Any]) -> None:
    schema = infer_schema_from_samples(case["samples"], **case["options"])
    assert to_openapi_components(schema, case["name"]) == {
        "components": {"schemas": {case["name"]: case["expected"]}}
    }


def test_openapi_component_names() -> None:
    schema = infer_schema_from_samples([None])
    assert to_openapi_components(schema)["components"]["schemas"] == {"Payload": {"type": "null"}}
    for name in ("", "nested/name", "bad name", "bad\n"):
        with pytest.raises(ValueError):
            to_openapi_components(schema, name)
