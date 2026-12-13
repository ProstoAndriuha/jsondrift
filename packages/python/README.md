# jsondrift (Python)

Zero-dependency JSON schema inference and API contract drift detector for Python (`>= 3.9`).

## Installation

```bash
pip install jsondrift
```

## Quick Start

```python
from jsondrift import diff, format_report, infer_schema_from_samples

baseline = {"id": 1, "user": {"name": "Alice", "email": "a@example.com"}}
candidate = {"id": "1", "user": {"name": "Bob"}, "role": "admin"}

report = diff(baseline, candidate)
print(report.has_breaking)  # True
print(format_report(report, "text"))
```

### Pytest helper

`assert_no_drift` compares a response with a recorded payload, several samples, or a stored schema, and turns a failure into one line per drifted path:

```python
from jsondrift.pytest import assert_no_drift

def test_users_endpoint(client):
    assert_no_drift(samples=RECORDED_SAMPLES, response_json=client.get("/users/1").json())

def test_a_change_we_allow(client):
    # warnings and non-breaking changes pass; only a breaking change fails
    assert_no_drift(schema=STORED_SCHEMA, response_json=client.get("/users/2").json(), allow_warnings=True)
```

It takes the same options as `diff()` (`ignore_paths`, `strict_numbers`, `check_formats`, `ignore_empty_arrays`, `allow_extra_fields`) and returns the `DriftReport`, so a test can assert on the summary as well.

### Multi-sample baseline inference

```python
schema = infer_schema_from_samples([
    {"id": 1, "bio": None, "tags": []},
    {"id": 2, "bio": "dev", "tags": ["python"]},
])
```

### CLI

```bash
jsondrift diff baseline.json candidate.json --ignore "$.meta.timestamp" --fail-on breaking
jsondrift infer sample1.json sample2.json > schema.json
jsondrift check schema.json candidate.json --format markdown
```
