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
