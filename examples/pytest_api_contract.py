"""FastAPI recipe for guarding an HTTP response against contract drift."""

from typing import Any, Sequence

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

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


@pytest.mark.parametrize("breaking", [False, True])
def test_users_endpoint_contract(breaking: bool) -> None:
    baseline_samples = [
        {"id": 1, "email": "alice@example.com", "bio": None, "timestamp": "2026-01-01T00:00:00Z"},
        {"id": 2, "email": "bob@example.com", "bio": "Engineer", "timestamp": "2026-01-02T00:00:00Z"},
    ]
    app = FastAPI()

    @app.get("/users/999")
    def get_user() -> dict[str, Any]:
        payload = {
            "id": 999,
            "bio": "Designer",
            "timestamp": "2026-12-06T09:00:00Z",
        }
        if not breaking:
            payload["email"] = "carol@example.com"
        return payload

    with TestClient(app) as client:
        response = client.get("/users/999")
    assert response.status_code == 200

    if breaking:
        with pytest.raises(AssertionError, match=r"\$\.email"):
            assert_no_contract_drift(baseline_samples, response.json())
    else:
        assert_no_contract_drift(baseline_samples, response.json())
