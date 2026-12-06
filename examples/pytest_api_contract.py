"""Drop-in pytest helper for guarding API responses against contract drift."""

from typing import Any, Sequence

from jsondrift import diff_schema, format_report, infer_schema_from_samples


def assert_no_contract_drift(
    baseline_samples: Sequence[Any],
    candidate_payload: Any,
    *,
    ignore_paths: Sequence[str] = ("$..request_id", "$.timestamp"),
    check_formats: bool = True,
) -> None:
    """Assert that a candidate API response has no breaking contract drift."""
    schema = infer_schema_from_samples(baseline_samples, check_formats=check_formats)
    report = diff_schema(
        schema,
        candidate_payload,
        ignore_paths=ignore_paths,
        check_formats=check_formats,
    )
    assert not report.has_breaking, format_report(report, "text")


def test_users_endpoint_contract() -> None:
    baseline_samples = [
        {"id": 1, "email": "alice@example.com", "bio": None, "timestamp": "2026-01-01T00:00:00Z"},
        {"id": 2, "email": "bob@example.com", "bio": "Engineer", "timestamp": "2026-01-02T00:00:00Z"},
    ]
    live_response = {
        "id": 999,
        "email": "carol@example.com",
        "bio": "Designer",
        "timestamp": "2026-12-06T09:00:00Z",
    }
    assert_no_contract_drift(baseline_samples, live_response)
