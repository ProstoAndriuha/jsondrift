"""The pytest helper (issue #9): one line per drifted path, in the assertion message."""

import pytest

from jsondrift import diff, infer_schema, infer_schema_from_samples
from jsondrift.pytest import assert_no_drift

RECORDED = {"id": 1, "name": "Alice", "email": "a@example.com", "tags": ["admin"]}


def test_matching_response_passes_and_returns_the_report():
    report = assert_no_drift(RECORDED, {"id": 7, "name": "Bob", "email": "b@example.com", "tags": []})
    assert report.has_drift is False
    assert report.summary.total == 0


def test_changed_type_fails_with_one_line_per_path():
    with pytest.raises(AssertionError) as caught:
        assert_no_drift(RECORDED, {"id": "1", "name": "Alice", "email": "a@example.com", "tags": ["admin"]})
    message = str(caught.value)
    assert "$.id" in message
    assert "breaking" in message
    assert "number -> string" in message
    assert message.startswith("response drifted from its JSON contract: 1 change(s), 1 breaking")


def test_removed_field_is_named_too():
    with pytest.raises(AssertionError) as caught:
        assert_no_drift(RECORDED, {"id": 1, "name": "Alice", "tags": ["admin"]})
    assert "$.email" in str(caught.value)


def test_schema_records_the_contract_instead_of_one_call():
    schema = infer_schema_from_samples([
        {"id": 1, "bio": None, "tags": []},
        {"id": 2, "bio": "dev", "tags": ["python"]},
    ])
    assert_no_drift(schema=schema, response_json={"id": 3, "bio": None, "tags": []})
    with pytest.raises(AssertionError):
        assert_no_drift(schema=schema, response_json={"id": {"0": 3}, "bio": None, "tags": []})


def test_non_breaking_change_can_be_allowed():
    extra = {**RECORDED, "role": "admin"}
    with pytest.raises(AssertionError):
        assert_no_drift(RECORDED, extra)
    report = assert_no_drift(RECORDED, extra, allow_warnings=True)
    assert report.summary.breaking == 0


def test_ignore_paths_are_honoured():
    moved = {**RECORDED, "id": "1"}
    assert_no_drift(RECORDED, moved, ignore_paths=["$.id"]).has_drift is False
    with pytest.raises(AssertionError):
        assert_no_drift(RECORDED, moved)


def test_exactly_one_source_is_required():
    with pytest.raises(ValueError, match="exactly one of baseline="):
        assert_no_drift(baseline=RECORDED, schema=infer_schema(RECORDED), response_json=RECORDED)
    with pytest.raises(ValueError, match="exactly one of baseline="):
        assert_no_drift(response_json=RECORDED)
    with pytest.raises(ValueError, match="exactly one of baseline="):
        assert_no_drift(samples=[RECORDED], baseline=RECORDED, response_json=RECORDED)


def test_several_samples_make_the_contract():
    samples = [{"id": 1, "bio": None, "tags": []}, {"id": 2, "bio": "dev", "tags": ["python"]}]
    assert_no_drift(samples=samples, response_json={"id": 3, "bio": None, "tags": ["api"]})
    with pytest.raises(AssertionError) as caught:
        assert_no_drift(samples=samples, response_json={"id": 3, "bio": 7, "tags": ["api"]})
    assert "$.bio" in str(caught.value)


def test_an_added_field_is_non_breaking_by_default():
    response = {**RECORDED, "created_at": "2026-12-10"}
    report = assert_no_drift(RECORDED, response, allow_warnings=True)
    assert report.summary.non_breaking == 1
    with pytest.raises(AssertionError):
        assert_no_drift(RECORDED, response)
    with pytest.raises(AssertionError) as caught:
        assert_no_drift(RECORDED, response, allow_extra_fields=False, allow_warnings=True)
    assert "(breaking)" in str(caught.value)


def test_the_helper_agrees_with_diff():
    changed = {"id": "1", "name": "Alice", "email": "a@example.com", "tags": ["admin"]}
    assert diff(RECORDED, changed).summary.total == 1
    with pytest.raises(AssertionError) as caught:
        assert_no_drift(RECORDED, changed)
    assert "1 change(s)" in str(caught.value)
