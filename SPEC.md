# `jsondrift` Specification (`v0.1.0`)

`jsondrift` infers structural JSON schemas from payloads or samples and detects contract drift between a baseline and candidate payload, separating harmless value changes from structural breaking changes with identical behavior across Python and TypeScript.

---

## 1. Public API

### Python (`jsondrift`, Python >= 3.9)

```python
from typing import Any, Literal, Optional, Sequence

Severity = Literal["breaking", "warning", "non_breaking"]
ChangeKind = Literal[
    "field_removed",
    "field_added",
    "became_optional",
    "type_changed",
    "became_null",
    "became_non_null",
    "format_changed",
    "array_emptied",
    "array_populated",
]
ReportFormat = Literal["text", "markdown", "json"]
SchemaNode = dict[str, Any]

def infer_schema(
    value: Any,
    *,
    strict_numbers: bool = False,
    check_formats: bool = False,
) -> SchemaNode: ...

def infer_schema_from_samples(
    samples: Sequence[Any],
    *,
    strict_numbers: bool = False,
    check_formats: bool = False,
) -> SchemaNode: ...

def diff_schema(
    schema: SchemaNode,
    candidate: Any,
    *,
    ignore_paths: Sequence[str] = (),
    strict_numbers: bool = False,
    check_formats: bool = False,
    ignore_empty_arrays: bool = True,
    allow_extra_fields: bool = True,
) -> DriftReport: ...

def diff(
    baseline: Any,
    candidate: Any,
    *,
    ignore_paths: Sequence[str] = (),
    strict_numbers: bool = False,
    check_formats: bool = False,
    ignore_empty_arrays: bool = True,
    allow_extra_fields: bool = True,
) -> DriftReport: ...

def format_report(
    report: DriftReport,
    format: ReportFormat = "text",
) -> str: ...
```

### TypeScript (`jsondrift`, strict mode, ESM + CJS + `.d.ts`)

```ts
export type Severity = "breaking" | "warning" | "non_breaking";
export type ChangeKind =
  | "field_removed"
  | "field_added"
  | "became_optional"
  | "type_changed"
  | "became_null"
  | "became_non_null"
  | "format_changed"
  | "array_emptied"
  | "array_populated";
export type ReportFormat = "text" | "markdown" | "json";

export interface InferOptions {
  strictNumbers?: boolean;
  strict_numbers?: boolean;
  checkFormats?: boolean;
  check_formats?: boolean;
}

export interface DiffOptions extends InferOptions {
  ignorePaths?: readonly string[];
  ignore_paths?: readonly string[];
  ignoreEmptyArrays?: boolean;
  ignore_empty_arrays?: boolean;
  allowExtraFields?: boolean;
  allow_extra_fields?: boolean;
}

export function inferSchema(value: unknown, options?: InferOptions): SchemaNode;
export function inferSchemaFromSamples(samples: readonly unknown[], options?: InferOptions): SchemaNode;
export function diffSchema(schema: SchemaNode, candidate: unknown, options?: DiffOptions): DriftReport;
export function diff(baseline: unknown, candidate: unknown, options?: DiffOptions): DriftReport;
export function formatReport(report: DriftReport, format?: ReportFormat): string;
```

> **TypeScript option parity:** Both camelCase (`strictNumbers`, `checkFormats`, `ignorePaths`, `ignoreEmptyArrays`, `allowExtraFields`) and snake_case (`strict_numbers`, `check_formats`, `ignore_paths`, `ignore_empty_arrays`, `allow_extra_fields`) are accepted. If both forms of an option are provided and differ, throw `RangeError`.

---

## 2. SchemaNode AST

A `SchemaNode` is a plain JSON-serializable object/dict:

- Primitives:
  - `{"type": "null"}`
  - `{"type": "boolean"}`
  - `{"type": "integer"}` (only when `strict_numbers=True` and the number has zero fractional part)
  - `{"type": "number"}`
  - `{"type": "string"}` or `{"type": "string", "format": "<fmt>"}` (when `check_formats=True` and matched)
- Composite:
  - `{"type": "array", "items": SchemaNode | null}` (`null` when inferred solely from empty array `[]`)
  - `{"type": "object", "fields": { [key: string]: SchemaNode }, "optional": string[]}` (`fields` keys and `optional` sorted by Unicode code point)
  - `{"type": "union", "variants": SchemaNode[]}` (flattened, merged by `variant["type"]`, sorted alphabetically by `variant["type"]`)

---

### OpenAPI 3.1 components

`to_openapi_components(schema, name="Payload")` in Python and
`toOpenApiComponents(schema, name = "Payload")` in TypeScript take an inferred
`SchemaNode` and return `{"components": {"schemas": {name: <schema>}}}`.
This is a fragment, not a document with paths or API metadata.
[Component names](https://spec.openapis.org/oas/v3.1.1.html#components-object)
must be nonempty and contain only ASCII letters, digits, dot, underscore or
hyphen; invalid names raise `ValueError` / `RangeError`.

- Object fields become `properties`. Non-optional names form `required` in Unicode
  code point order. Omit `required` when empty. Additional properties remain allowed.
- Arrays with no observed elements use `items: {}`; otherwise convert items recursively.
- Unions become `anyOf`, not `oneOf` (an integer also satisfies `number`).
  Explicit nulls use `type: "null"`, independent of property presence.
- Primitive types stay unchanged. Preserve detected string formats as
  `x-jsondrift-format` hints, not standard `format` constraints. Detection
  checks shape, not conformance: a timestamp without an offset can look like
  `iso-datetime` but fail a validator that enforces `date-time`.

---

## 3. Type & Number Semantics (Cross-Language Parity)

- **Boolean vs Integer:** In Python, `isinstance(v, bool)` MUST be checked before `isinstance(v, int)`.
- **Non-finite numbers:** `NaN`, `Infinity`, and `-Infinity` MUST raise `ValueError` (Python) or `RangeError` (TypeScript).
- **Non-JSON values:** Unsupported values (`set`, `bytes`, functions, symbols, `bigint`, `undefined` at root or inside arrays) MUST raise `ValueError` (Python) or `RangeError` (TypeScript). In JS/TS objects, keys whose value is `undefined` are treated as absent (matching `JSON.stringify`).
- **Number strictness:**
  - `strict_numbers=False` (default): all finite numbers infer as `"number"`.
  - `strict_numbers=True`: finite numbers with zero fractional part (`isinstance(v, int)` or `v.is_integer()` in Python; `Number.isInteger(v)` in TypeScript) infer as `"integer"`; all other finite numbers infer as `"number"`.
- **Empty samples:** Calling `infer_schema_from_samples([])` / `inferSchemaFromSamples([])` raises `ValueError` (Python) / `RangeError` (TypeScript).

---

## 4. String Format Detection (`check_formats=True`)

Checked in exact priority order (ASCII-only):

1. `"uuid"`: `^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$`
2. `"iso-datetime"`: `^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?$`
3. `"iso-date"`: `^\d{4}-\d{2}-\d{2}$`
4. `"uri"`: `^https?://[^\s/$.?#].[^\s]*$`
5. `"email"`: `^[^\s@]+@[^\s@]+\.[^\s@]+$`

When merging two `"string"` nodes, preserve `"format"` only if both have the exact same `"format"`; otherwise omit `"format"`.

---

## 5. Canonical JSON Paths & `ignore_paths`

- Root: `"$"`
- Object key `k`:
  - If `k` matches `^[A-Za-z_][A-Za-z0-9_]*$`, append `.{k}` (e.g. `$.user.id`).
  - Otherwise append `[{json_string(k)}]` using `json.dumps(k, ensure_ascii=False)` in Python / `JSON.stringify(k)` in TypeScript (e.g. `$["a.b"]`).
- Array element: append `[*]`.

### Pattern Normalization & Matching
- If an ignore pattern does not start with `"$"`, prepend `"$."`.
- `$..` is accepted as shorthand for `$.**` (e.g. `$..timestamp` matches `$.timestamp`, `$.a.timestamp`, `$.items[*].timestamp`).
- Tokenize paths and patterns into segments (`$`, `.key` -> `key`, `["key"]` -> `key`, `[*]` -> `[*]`, `**` -> `**`, `*` -> `*`).
- `*` matches any single segment (including `[*]`).
- `**` matches zero or more segments.
- If a pattern matches the full path OR any prefix of the path, that path and its entire subtree are ignored.

---

## 6. Diff Rules, Severities, and Exact Messages

Let `format_type(node)` be:
- Primitive (`null`, `boolean`, `integer`, `number`): its `type`
- `string`: `"string(<format>)"` if `format` is present, else `"string"`
- `array`: `"array<unknown>"` if `items is None` else `"array<" + format_type(items) + ">"`
- `object`: `"object"`
- `union`: `" | ".join(format_type(v) for v in variants)`

Rules:
1. `field_removed` (`breaking`): key in baseline `fields` (not in baseline `optional`), absent in candidate `fields`.
   - `expected = format_type(base_field)`, `actual = null`
   - `message = f"Field removed at {path} (was {expected})"`
2. `became_optional` (`breaking`): key required in baseline `fields`, present in candidate `fields` AND in candidate `optional`.
   - `expected = format_type(base_field)`, `actual = format_type(cand_field)`
   - `message = f"Required field became optional at {path}"`
3. `field_added` (`non_breaking` if `allow_extra_fields=True`, else `breaking`): key absent in baseline `fields`, present in candidate `fields`.
   - `expected = null`, `actual = format_type(cand_field)`
   - `message = f"Field added at {path} ({actual})"`
4. `became_null` (`breaking`): baseline does not allow `"null"`, candidate is `"null"` or a union containing `"null"`.
   - `expected = format_type(base)`, `actual = format_type(cand)`
   - `message = f"Value became null at {path}: expected {expected}, got {actual}"`
5. `became_non_null` (`warning`): baseline is `"null"`, candidate is non-null (or union not just null).
   - `expected = "null"`, `actual = format_type(cand)`
   - `message = f"Null field populated at {path}: expected null, got {actual}"`
6. `type_changed` (`breaking`): type mismatch (candidate allows a type not allowed by baseline) not covered by `became_null` or `became_non_null`.
   - `expected = format_type(base)`, `actual = format_type(cand)`
   - `message = f"Type changed at {path}: expected {expected}, got {actual}"`
7. `format_changed` (`warning`): `check_formats=True`, both contain `"string"`, baseline string has `format`, candidate string has a different or missing `format`.
   - `expected = f"string({base_fmt})"`, `actual = f"string({cand_fmt})"` if `cand_fmt` else `"string"`
   - `message = f"Format changed at {path}: expected {expected}, got {actual}"`
8. `array_emptied` (`warning`): `ignore_empty_arrays=False`, baseline `items` is non-null, candidate `items` is null.
   - `expected = format_type(base)`, `actual = "array<unknown>"`
   - `message = f"Array became empty at {path}"`
9. `array_populated` (`non_breaking`): `ignore_empty_arrays=False`, baseline `items` is null, candidate `items` is non-null.
   - `expected = "array<unknown>"`, `actual = format_type(cand)`
   - `message = f"Empty array populated at {path}: got {actual}"`

**Union recursion:** When both baseline and candidate contain an `"object"` variant (directly or inside a union), recursively diff the object variants; same for `"array"` variants and `"string"` variants.

**Deterministic sorting:** Sort `changes` by `(change.path, change.kind)` ascending using Unicode code-point lexicographical order.

---

## 7. `DriftReport` Shape & Formatting

```json
{
  "has_drift": false,
  "has_breaking": false,
  "summary": {
    "total": 0,
    "breaking": 0,
    "warning": 0,
    "non_breaking": 0
  },
  "changes": []
}
```

### `format_report(report, format)`
- `"json"`: pretty-printed JSON with 2-space indent (`ensure_ascii=False`).
- `"text"`:
  - No changes: `"No schema drift detected."`
  - With changes:
    ```text
    Schema drift detected: <total> change(s) (<breaking> breaking, <warning> warning, <non_breaking> non-breaking)
      [<SEVERITY>] <kind>: <message>
    ```
- `"markdown"`:
  - No changes: `"### JSON Drift Report\n\nNo schema drift detected."`
  - With changes: Markdown heading, bullet summary, and GFM table with columns `Severity | Kind | Path | Message`.
- Unknown format raises `ValueError` (Python) / `RangeError` (TypeScript).

---

## 8. Quiet CLI Output

For `diff`, `check`, and `infer`, `-q` and `--quiet` suppress normal standard
output (including formatted reports and inferred schemas), not error messages
on standard error. Commands still read and process their inputs; the flag
does not change exit codes or the effect of `--fail-on`. Explicit help
output is not suppressed.

---

## 9. Opt-in Rename Hints (`detect_renames` / `detectRenames` / `--detect-renames`)

Default: `false`. When disabled, `DriftChange` objects omit `hint` and behavior is unchanged.

When enabled, `field_removed` and `field_added` remain separate changes with identical `kind`, `severity`, `summary`, `has_drift`, `has_breaking`, and CLI exit codes. In addition, pairs sharing the same parent object path and identical formatted type (`removed.expected == added.actual`) with normalized lowercased Levenshtein similarity `>= 0.6` are matched greedily 1-to-1 in descending score, ascending `(removed.path, added.path)` code-point order:

- `hint = "possible rename: <removed.path> -> <added.path>"` on both matched changes.
- `"json"` format includes `"hint"` only on matched changes.
- `"text"` format appends ` (hint: <hint>)`.
- `"markdown"` format appends ` *(hint: <hint>)*` to the `Message` column.
