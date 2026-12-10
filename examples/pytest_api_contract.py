"""Drop-in pytest helper for guarding API responses against contract drift."""

from typing import Any

import pytest

from jsondrift.pytest import assert_no_drift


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
    assert_no_drift(
        samples=baseline_samples,
        response_json=live_response,
        ignore_paths=("$..request_id", "$.timestamp"),
        check_formats=True,
    )


def test_a_breaking_change_is_reported_by_path() -> None:
    baseline_samples = [{"id": 1, "email": "alice@example.com"}]
    with pytest.raises(AssertionError, match=r"\$\.id: type_changed \(breaking\) number -> string"):
        assert_no_drift(samples=baseline_samples, response_json={"id": "999", "email": "carol@example.com"})
