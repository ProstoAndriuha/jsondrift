"""FastAPI recipe for guarding an HTTP response against contract drift."""

from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from jsondrift.pytest import assert_no_drift


@pytest.mark.parametrize("breaking", [False, True])
def test_users_endpoint_contract(breaking: bool) -> None:
    baseline_samples = [
        {"id": 1, "email": "alice@example.com", "bio": None, "timestamp": "2026-01-01T00:00:00Z"},
        {"id": 2, "email": "bob@example.com", "bio": "Engineer", "timestamp": "2026-01-02T00:00:00Z"},
    ]
    app = FastAPI()

    @app.get("/users/999")
    def get_user() -> dict[str, Any]:
        payload: dict[str, Any] = {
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
            assert_no_drift(
                samples=baseline_samples,
                response_json=response.json(),
                ignore_paths=("$..request_id", "$.timestamp"),
                check_formats=True,
            )
    else:
        assert_no_drift(
            samples=baseline_samples,
            response_json=response.json(),
            ignore_paths=("$..request_id", "$.timestamp"),
            check_formats=True,
        )
