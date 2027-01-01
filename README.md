# jsondrift

**Zero-dependency JSON schema inference and API contract drift detector** for Python (`>= 3.9`) and TypeScript/JavaScript (`Node >= 18`).

`jsondrift` compares JSON payloads (or inferred multi-sample schemas) to detect structural breaking changes—removed fields, newly optional fields, type changes, nullability regressions, and format drift—while ignoring harmless volatile value changes such as IDs, timestamps, prices, and array lengths.

## Why `jsondrift`?

- **Zero runtime dependencies** in both Python and TypeScript (standard library only).
- **100% cross-language parity** verified against shared fixtures (`SPEC.md`).
- **Multi-sample schema inference** (`infer_schema_from_samples` / `inferSchemaFromSamples`) so optional or nullable baseline fields do not cause false positives.
- **CI-ready CLI** with `--fail-on`, `--ignore` wildcards (`$.items[*].debug`, `$..timestamp`), and `text` / `markdown` / `json` outputs.

## Installation

### Python

```bash
pip install jsondrift
```

### TypeScript / JavaScript

```bash
npm install jsondrift
```

## Usage

### Python

```python
from jsondrift import diff, format_report, infer_schema_from_samples, diff_schema

baseline = {"id": 101, "user": {"name": "Alice", "email": "alice@example.com"}}
candidate = {"id": 999, "user": {"name": "Bob"}}

report = diff(baseline, candidate)
if report.has_breaking:
    print(format_report(report, "text"))

# Multi-sample baseline
schema = infer_schema_from_samples([
    {"id": 1, "bio": None, "tags": []},
    {"id": 2, "bio": "hello", "tags": ["api"]},
])
report = diff_schema(schema, {"id": 3, "bio": "world"})
```

In a test, `assert_no_drift` keeps the report boilerplate out of the test and puts every drifted path in the assertion message:

```python
from jsondrift.pytest import assert_no_drift

def test_users_endpoint(client):
    assert_no_drift(samples=RECORDED, response_json=client.get("/users/1").json())
```

### TypeScript / JavaScript

```ts
import { diff, diffSchema, formatReport, inferSchemaFromSamples } from "jsondrift";

const baseline = { id: 101, user: { name: "Alice", email: "alice@example.com" } };
const candidate = { id: 999, user: { name: "Bob" } };

const report = diff(baseline, candidate);
if (report.has_breaking) {
  console.log(formatReport(report, "text"));
}

// Multi-sample baseline
const schema = inferSchemaFromSamples([
  { id: 1, bio: null, tags: [] },
  { id: 2, bio: "hello", tags: ["api"] },
]);
const check = diffSchema(schema, { id: 3, bio: "world" });
```

### Export OpenAPI 3.1 components

Turn an inferred schema into a reusable component. For example, the field
`note` below is optional, while `id` is required:

```python
from jsondrift import infer_schema_from_samples, to_openapi_components

samples = [{"id": 1, "note": "draft"}, {"id": 2}]
fragment = to_openapi_components(infer_schema_from_samples(samples), "Order")
```

```ts
import { inferSchemaFromSamples, toOpenApiComponents } from "jsondrift";

const samples = [{ id: 1, note: "draft" }, { id: 2 }];
const fragment = toOpenApiComponents(inferSchemaFromSamples(samples), "Order");
```

Use `fragment.components.schemas` (Python: `fragment["components"]["schemas"]`)
in an existing OpenAPI document. The default component name is `Payload`.
See [the mapping rules](SPEC.md#openapi-31-components) for unions and empty arrays.

### CLI

```bash
# Compare two payloads (exits 1 if breaking drift is found)
jsondrift diff baseline.json candidate.json --ignore "$.meta.timestamp" --fail-on breaking

# Add opt-in advisory rename hints (keeps field_removed/field_added & exit codes unchanged)
jsondrift diff baseline.json candidate.json --detect-renames

# Infer a schema from multiple samples
jsondrift infer sample1.json sample2.json --strict-numbers --check-formats > schema.json

# Validate a candidate against a saved schema and emit Markdown for PR comments
jsondrift check schema.json candidate.json --format markdown
```

Use `-q` / `--quiet` when a script only needs the exit status. It suppresses
reports from `diff` and `check` and schema output from `infer`, without changing
exit codes or hiding errors.

```bash
jsondrift diff baseline.json candidate.json --quiet --fail-on breaking
```

### GitHub Actions CI Example

```yaml
- name: Check API contract drift
  run: |
    npx jsondrift diff fixtures/api-baseline.json tmp/api-latest.json \
      --ignore "$..request_id" \
      --ignore "$.timestamp" \
      --format markdown >> "$GITHUB_STEP_SUMMARY"
```

## Examples

Ready-to-copy integrations in [`examples/`](./examples):

- [`examples/pytest_api_contract.py`](./examples/pytest_api_contract.py) — FastAPI response contract test with pytest
- [`examples/vitest_api_contract.test.ts`](./examples/vitest_api_contract.test.ts) — Express response contract test with Vitest
- [`examples/github_actions_pr_comment.yml`](./examples/github_actions_pr_comment.yml) — GitHub Actions workflow writing Markdown drift summaries
- [`examples/gitlab_ci.yml`](./examples/gitlab_ci.yml) — GitLab CI job that fails on breaking drift
- [`examples/pre_commit_config.yml`](./examples/pre_commit_config.yml) — local pre-commit hook that blocks commits on breaking drift

The FastAPI and Express recipes exercise real endpoints and show both a
compatible response and a missing required field. Each recipe uses only local
test endpoints. From the repository root, run the FastAPI recipe in an
activated virtual environment:

```bash
python -m pip install ./packages/python fastapi httpx pytest
python -m pytest examples/pytest_api_contract.py
```

For Express, build the local TypeScript package and copy
`examples/vitest_api_contract.test.ts` to a separate Node project:

```bash
npm ci --prefix packages/typescript
npm run build --prefix packages/typescript
```

In that project, install the local package and the example's dependencies:

```bash
npm install /path/to/jsondrift/packages/typescript express supertest
npm install -D vitest@^2
npx vitest run vitest_api_contract.test.ts
```

The GitLab and pre-commit examples compare a checked-in `fixtures/api-baseline.json` with
`tmp/api-candidate.json`. Generate the candidate response before running the
hook or CI job, or replace those paths with your own. In GitLab, add the job
to `.gitlab-ci.yml` and make the candidate available in the job's workspace.

For pre-commit, merge the example into `.pre-commit-config.yaml`, install
`jsondrift` and `pre-commit` in your active Python environment, then run
`pre-commit install`. The hook compares the same two paths on every commit
instead of receiving the list of staged files.

## License

MIT — Copyright (c) 2026 Andrei
