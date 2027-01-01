from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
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

_IDENT_RE = re.compile(r"\A[A-Za-z_][A-Za-z0-9_]*\Z")

_FORMAT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "uuid",
        re.compile(
            r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
            re.ASCII,
        ),
    ),
    (
        "iso-datetime",
        re.compile(
            r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?",
            re.ASCII,
        ),
    ),
    (
        "iso-date",
        re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII),
    ),
    (
        "uri",
        re.compile(r"https?://[^\s/$.?#].[^\s]*", re.ASCII),
    ),
    (
        "email",
        re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+", re.ASCII),
    ),
)


@dataclass(frozen=True)
class DriftChange:
    """Single detected structural drift between baseline and candidate."""

    path: str
    kind: ChangeKind
    severity: Severity
    expected: Optional[str]
    actual: Optional[str]
    message: str
    hint: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "path": self.path,
            "kind": self.kind,
            "severity": self.severity,
            "expected": self.expected,
            "actual": self.actual,
            "message": self.message,
        }
        if self.hint is not None:
            out["hint"] = self.hint
        return out


@dataclass(frozen=True)
class DriftSummary:
    """Counts of drift changes grouped by severity."""

    total: int
    breaking: int
    warning: int
    non_breaking: int

    def to_dict(self) -> dict[str, int]:
        return {
            "total": self.total,
            "breaking": self.breaking,
            "warning": self.warning,
            "non_breaking": self.non_breaking,
        }


@dataclass(frozen=True)
class DriftReport:
    """Complete drift comparison report."""

    has_drift: bool
    has_breaking: bool
    summary: DriftSummary
    changes: tuple[DriftChange, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "has_drift": self.has_drift,
            "has_breaking": self.has_breaking,
            "summary": self.summary.to_dict(),
            "changes": [c.to_dict() for c in self.changes],
        }


def _detect_string_format(value: str) -> Optional[str]:
    for fmt_name, pattern in _FORMAT_PATTERNS:
        if pattern.fullmatch(value):
            return fmt_name
    return None


def _is_integer_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    if isinstance(value, float):
        return math.isfinite(value) and value.is_integer()
    return False


def infer_schema(
    value: Any,
    *,
    strict_numbers: bool = False,
    check_formats: bool = False,
) -> SchemaNode:
    """Infer a SchemaNode AST from a single JSON-compatible Python value."""
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"Non-finite number is not valid JSON: {value!r}")
        if strict_numbers and _is_integer_number(value):
            return {"type": "integer"}
        return {"type": "number"}
    if isinstance(value, str):
        if check_formats:
            fmt = _detect_string_format(value)
            if fmt is not None:
                return {"type": "string", "format": fmt}
        return {"type": "string"}
    if isinstance(value, list):
        if not value:
            return {"type": "array", "items": None}
        merged_items = infer_schema(
            value[0],
            strict_numbers=strict_numbers,
            check_formats=check_formats,
        )
        for item in value[1:]:
            item_schema = infer_schema(
                item,
                strict_numbers=strict_numbers,
                check_formats=check_formats,
            )
            merged_items = _merge_schemas(merged_items, item_schema)
        return {"type": "array", "items": merged_items}
    if isinstance(value, dict):
        fields: dict[str, SchemaNode] = {}
        for key in sorted(value.keys()):
            if not isinstance(key, str):
                raise ValueError(f"Object keys must be strings, got {type(key).__name__}")
            fields[key] = infer_schema(
                value[key],
                strict_numbers=strict_numbers,
                check_formats=check_formats,
            )
        return {"type": "object", "fields": fields, "optional": []}

    raise ValueError(f"Unsupported non-JSON value of type {type(value).__name__}")


def infer_schema_from_samples(
    samples: Sequence[Any],
    *,
    strict_numbers: bool = False,
    check_formats: bool = False,
) -> SchemaNode:
    """Infer a unified SchemaNode from one or more JSON-compatible samples."""
    if len(samples) == 0:
        raise ValueError("samples must contain at least one value")
    merged = infer_schema(
        samples[0],
        strict_numbers=strict_numbers,
        check_formats=check_formats,
    )
    for sample in samples[1:]:
        node = infer_schema(
            sample,
            strict_numbers=strict_numbers,
            check_formats=check_formats,
        )
        merged = _merge_schemas(merged, node)
    return merged


def _openapi_schema(node: SchemaNode) -> dict[str, Any]:
    kind = node["type"]
    if kind == "object":
        fields = node["fields"]
        optional = set(node["optional"])
        names = sorted(fields)
        required = [name for name in names if name not in optional]
        properties = {name: _openapi_schema(fields[name]) for name in names}
        result: dict[str, Any] = {"type": "object", "properties": properties}
        if required:
            result["required"] = required
        return result
    if kind == "array":
        items = node["items"]
        return {"type": "array", "items": _openapi_schema(items) if items is not None else {}}
    if kind == "union":
        return {"anyOf": [_openapi_schema(variant) for variant in node["variants"]]}
    if kind == "string" and "format" in node:
        return {"type": "string", "x-jsondrift-format": node["format"]}
    return {"type": kind}


def to_openapi_components(schema: SchemaNode, name: str = "Payload") -> dict[str, Any]:
    """Wrap an inferred schema in an OpenAPI 3.1 components fragment."""
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9._-]+", name):
        raise ValueError("Invalid OpenAPI component name")
    return {"components": {"schemas": {name: _openapi_schema(schema)}}}


def _flatten_variants(node: SchemaNode) -> list[SchemaNode]:
    if node.get("type") == "union":
        out: list[SchemaNode] = []
        for variant in node.get("variants", []):
            out.extend(_flatten_variants(variant))
        return out
    return [node]


def _merge_same_type(a: SchemaNode, b: SchemaNode) -> SchemaNode:
    kind = a["type"]
    if kind in ("null", "boolean", "integer", "number"):
        return {"type": kind}
    if kind == "string":
        fmt_a = a.get("format")
        fmt_b = b.get("format")
        if fmt_a is not None and fmt_a == fmt_b:
            return {"type": "string", "format": fmt_a}
        return {"type": "string"}
    if kind == "array":
        items_a = a.get("items")
        items_b = b.get("items")
        if items_a is None and items_b is None:
            return {"type": "array", "items": None}
        if items_a is None:
            return {"type": "array", "items": items_b}
        if items_b is None:
            return {"type": "array", "items": items_a}
        return {"type": "array", "items": _merge_schemas(items_a, items_b)}
    if kind == "object":
        fields_a: dict[str, SchemaNode] = a.get("fields", {})
        fields_b: dict[str, SchemaNode] = b.get("fields", {})
        opt_a = set(a.get("optional", []))
        opt_b = set(b.get("optional", []))
        all_keys = sorted(set(fields_a.keys()) | set(fields_b.keys()))
        merged_fields: dict[str, SchemaNode] = {}
        merged_optional: list[str] = []
        for key in all_keys:
            in_a = key in fields_a
            in_b = key in fields_b
            if in_a and in_b:
                merged_fields[key] = _merge_schemas(fields_a[key], fields_b[key])
                if key in opt_a or key in opt_b:
                    merged_optional.append(key)
            elif in_a:
                merged_fields[key] = fields_a[key]
                merged_optional.append(key)
            else:
                merged_fields[key] = fields_b[key]
                merged_optional.append(key)
        return {"type": "object", "fields": merged_fields, "optional": merged_optional}
    raise ValueError(f"Unknown schema node type: {kind!r}")


def _merge_schemas(a: SchemaNode, b: SchemaNode) -> SchemaNode:
    by_type: dict[str, SchemaNode] = {}
    for variant in _flatten_variants(a) + _flatten_variants(b):
        vtype = variant["type"]
        if vtype in by_type:
            by_type[vtype] = _merge_same_type(by_type[vtype], variant)
        else:
            by_type[vtype] = variant
    sorted_variants = [by_type[k] for k in sorted(by_type.keys())]
    if len(sorted_variants) == 1:
        return sorted_variants[0]
    return {"type": "union", "variants": sorted_variants}


def _format_type(node: SchemaNode) -> str:
    kind = node["type"]
    if kind in ("null", "boolean", "integer", "number", "object"):
        return str(kind)
    if kind == "string":
        fmt = node.get("format")
        if fmt is not None:
            return f"string({fmt})"
        return "string"
    if kind == "array":
        items = node.get("items")
        if items is None:
            return "array<unknown>"
        return f"array<{_format_type(items)}>"
    if kind == "union":
        return " | ".join(_format_type(v) for v in node["variants"])
    raise ValueError(f"Unknown schema node type: {kind!r}")


def _join_key(parent_path: str, key: str) -> str:
    if _IDENT_RE.match(key):
        return f"{parent_path}.{key}"
    return f"{parent_path}[{json.dumps(key, ensure_ascii=False)}]"


def _tokenize_path(raw: str) -> list[str]:
    text = raw.strip()
    if not text:
        raise ValueError("Path pattern cannot be empty")
    if not text.startswith("$"):
        text = f"$.{text}"
    tokens: list[str] = ["$"]
    i = 1
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == ".":
            if i + 1 < n and text[i + 1] == ".":
                tokens.append("**")
                i += 2
            else:
                i += 1
        elif ch == "[":
            if text.startswith("[*]", i):
                tokens.append("[*]")
                i += 3
            elif i + 1 < n and text[i + 1] == '"':
                j = i + 2
                escaped = False
                while j < n:
                    c = text[j]
                    if escaped:
                        escaped = False
                    elif c == "\\":
                        escaped = True
                    elif c == '"':
                        break
                    j += 1
                if j >= n or j + 1 >= n or text[j + 1] != "]":
                    raise ValueError(f"Invalid bracketed key in path: {raw!r}")
                key = json.loads(text[i + 1 : j + 1])
                tokens.append(key)
                i = j + 2
            else:
                end = text.find("]", i + 1)
                if end == -1:
                    raise ValueError(f"Unclosed bracket in path: {raw!r}")
                tokens.append(text[i : end + 1])
                i = end + 1
        else:
            start = i
            while i < n and text[i] not in ".[":
                i += 1
            tokens.append(text[start:i])
    return tokens


def _match_pattern(pattern_tokens: list[str], path_tokens: list[str]) -> bool:
    plen = len(pattern_tokens)
    slen = len(path_tokens)
    memo: dict[tuple[int, int], bool] = {}

    def dp(pi: int, si: int) -> bool:
        if pi == plen:
            return True
        state = (pi, si)
        if state in memo:
            return memo[state]
        tok = pattern_tokens[pi]
        res = False
        if tok == "**":
            if dp(pi + 1, si):
                res = True
            elif si < slen and dp(pi, si + 1):
                res = True
        elif si < slen:
            if tok == "*" or tok == path_tokens[si]:
                res = dp(pi + 1, si + 1)
        memo[state] = res
        return res

    return dp(0, 0)


def _is_ignored(path: str, compiled_ignores: list[list[str]]) -> bool:
    if not compiled_ignores:
        return False
    path_tokens = _tokenize_path(path)
    return any(_match_pattern(pat, path_tokens) for pat in compiled_ignores)


def _find_variant(variants: list[SchemaNode], kind: str) -> Optional[SchemaNode]:
    for variant in variants:
        if variant["type"] == kind:
            return variant
    return None


def _diff_nodes(
    base: SchemaNode,
    cand: SchemaNode,
    path: str,
    compiled_ignores: list[list[str]],
    check_formats: bool,
    ignore_empty_arrays: bool,
    allow_extra_fields: bool,
    changes: list[DriftChange],
) -> None:
    if _is_ignored(path, compiled_ignores):
        return

    base_variants = _flatten_variants(base)
    cand_variants = _flatten_variants(cand)
    base_types = {v["type"] for v in base_variants}
    cand_types = {v["type"] for v in cand_variants}

    if not cand_types.issubset(base_types):
        expected = _format_type(base)
        actual = _format_type(cand)
        if "null" not in base_types and "null" in cand_types:
            changes.append(
                DriftChange(
                    path=path,
                    kind="became_null",
                    severity="breaking",
                    expected=expected,
                    actual=actual,
                    message=f"Value became null at {path}: expected {expected}, got {actual}",
                )
            )
        elif base_types == {"null"} and cand_types != {"null"}:
            changes.append(
                DriftChange(
                    path=path,
                    kind="became_non_null",
                    severity="warning",
                    expected="null",
                    actual=actual,
                    message=f"Null field populated at {path}: expected null, got {actual}",
                )
            )
        else:
            changes.append(
                DriftChange(
                    path=path,
                    kind="type_changed",
                    severity="breaking",
                    expected=expected,
                    actual=actual,
                    message=f"Type changed at {path}: expected {expected}, got {actual}",
                )
            )

    if check_formats:
        base_str = _find_variant(base_variants, "string")
        cand_str = _find_variant(cand_variants, "string")
        if base_str is not None and cand_str is not None:
            base_fmt = base_str.get("format")
            cand_fmt = cand_str.get("format")
            if base_fmt is not None and cand_fmt != base_fmt:
                expected_fmt = f"string({base_fmt})"
                actual_fmt = f"string({cand_fmt})" if cand_fmt is not None else "string"
                changes.append(
                    DriftChange(
                        path=path,
                        kind="format_changed",
                        severity="warning",
                        expected=expected_fmt,
                        actual=actual_fmt,
                        message=f"Format changed at {path}: expected {expected_fmt}, got {actual_fmt}",
                    )
                )

    base_arr = _find_variant(base_variants, "array")
    cand_arr = _find_variant(cand_variants, "array")
    if base_arr is not None and cand_arr is not None:
        base_items = base_arr.get("items")
        cand_items = cand_arr.get("items")
        if base_items is None and cand_items is not None:
            if not ignore_empty_arrays:
                actual_arr = _format_type(cand_arr)
                changes.append(
                    DriftChange(
                        path=path,
                        kind="array_populated",
                        severity="non_breaking",
                        expected="array<unknown>",
                        actual=actual_arr,
                        message=f"Empty array populated at {path}: got {actual_arr}",
                    )
                )
        elif base_items is not None and cand_items is None:
            if not ignore_empty_arrays:
                expected_arr = _format_type(base_arr)
                changes.append(
                    DriftChange(
                        path=path,
                        kind="array_emptied",
                        severity="warning",
                        expected=expected_arr,
                        actual="array<unknown>",
                        message=f"Array became empty at {path}",
                    )
                )
        elif base_items is not None and cand_items is not None:
            _diff_nodes(
                base_items,
                cand_items,
                f"{path}[*]",
                compiled_ignores,
                check_formats,
                ignore_empty_arrays,
                allow_extra_fields,
                changes,
            )

    base_obj = _find_variant(base_variants, "object")
    cand_obj = _find_variant(cand_variants, "object")
    if base_obj is not None and cand_obj is not None:
        b_fields: dict[str, SchemaNode] = base_obj.get("fields", {})
        c_fields: dict[str, SchemaNode] = cand_obj.get("fields", {})
        b_opt = set(base_obj.get("optional", []))
        c_opt = set(cand_obj.get("optional", []))
        for key in sorted(set(b_fields.keys()) | set(c_fields.keys())):
            child_path = _join_key(path, key)
            if _is_ignored(child_path, compiled_ignores):
                continue
            in_b = key in b_fields
            in_c = key in c_fields
            if in_b and not in_c:
                if key not in b_opt:
                    expected_field = _format_type(b_fields[key])
                    changes.append(
                        DriftChange(
                            path=child_path,
                            kind="field_removed",
                            severity="breaking",
                            expected=expected_field,
                            actual=None,
                            message=f"Field removed at {child_path} (was {expected_field})",
                        )
                    )
            elif not in_b and in_c:
                actual_field = _format_type(c_fields[key])
                severity: Severity = "non_breaking" if allow_extra_fields else "breaking"
                changes.append(
                    DriftChange(
                        path=child_path,
                        kind="field_added",
                        severity=severity,
                        expected=None,
                        actual=actual_field,
                        message=f"Field added at {child_path} ({actual_field})",
                    )
                )
            else:
                if key not in b_opt and key in c_opt:
                    changes.append(
                        DriftChange(
                            path=child_path,
                            kind="became_optional",
                            severity="breaking",
                            expected=_format_type(b_fields[key]),
                            actual=_format_type(c_fields[key]),
                            message=f"Required field became optional at {child_path}",
                        )
                    )
                _diff_nodes(
                    b_fields[key],
                    c_fields[key],
                    child_path,
                    compiled_ignores,
                    check_formats,
                    ignore_empty_arrays,
                    allow_extra_fields,
                    changes,
                )


def _split_parent_and_key(path: str) -> Optional[tuple[str, str]]:
    if path.endswith('"]'):
        idx = path.rfind('["')
        if idx <= 0:
            return None
        try:
            key = json.loads(path[idx + 1 : -1])
        except ValueError:
            return None
        if not isinstance(key, str):
            return None
        return path[:idx], key
    dot = path.rfind(".")
    if dot <= 0:
        return None
    key = path[dot + 1 :]
    if not _IDENT_RE.fullmatch(key):
        return None
    return path[:dot], key


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _rename_similarity(a: str, b: str) -> float:
    la = a.lower()
    lb = b.lower()
    max_len = max(len(la), len(lb))
    if max_len == 0:
        return 0.0
    return 1.0 - (_levenshtein(la, lb) / max_len)


def _annotate_rename_hints(changes: list[DriftChange], threshold: float = 0.6) -> list[DriftChange]:
    removed: list[tuple[int, str, str, str]] = []
    added: list[tuple[int, str, str, str]] = []
    for idx, ch in enumerate(changes):
        if ch.kind == "field_removed" and ch.expected is not None:
            parts = _split_parent_and_key(ch.path)
            if parts is not None:
                removed.append((idx, parts[0], parts[1], ch.expected))
        elif ch.kind == "field_added" and ch.actual is not None:
            parts = _split_parent_and_key(ch.path)
            if parts is not None:
                added.append((idx, parts[0], parts[1], ch.actual))

    if not removed or not added:
        return changes

    candidates: list[tuple[float, str, str, int, int]] = []
    for r_idx, r_parent, r_key, r_type in removed:
        for a_idx, a_parent, a_key, a_type in added:
            if r_parent != a_parent or r_type != a_type:
                continue
            score = _rename_similarity(r_key, a_key)
            if score >= threshold:
                candidates.append((score, changes[r_idx].path, changes[a_idx].path, r_idx, a_idx))

    if not candidates:
        return changes

    candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
    used_removed: set[int] = set()
    used_added: set[int] = set()
    hints: dict[int, str] = {}
    for _, r_path, a_path, r_idx, a_idx in candidates:
        if r_idx in used_removed or a_idx in used_added:
            continue
        used_removed.add(r_idx)
        used_added.add(a_idx)
        hint = f"possible rename: {r_path} -> {a_path}"
        hints[r_idx] = hint
        hints[a_idx] = hint

    if not hints:
        return changes

    return [
        DriftChange(
            path=ch.path,
            kind=ch.kind,
            severity=ch.severity,
            expected=ch.expected,
            actual=ch.actual,
            message=ch.message,
            hint=hints[idx],
        )
        if idx in hints
        else ch
        for idx, ch in enumerate(changes)
    ]


def _validate_schema_node(schema: Any) -> SchemaNode:
    if not isinstance(schema, dict) or not isinstance(schema.get("type"), str):
        raise ValueError("schema must be a valid SchemaNode dict with a string 'type'")
    return schema


def diff_schema(
    schema: SchemaNode,
    candidate: Any,
    *,
    ignore_paths: Sequence[str] = (),
    strict_numbers: bool = False,
    check_formats: bool = False,
    ignore_empty_arrays: bool = True,
    allow_extra_fields: bool = True,
    detect_renames: bool = False,
) -> DriftReport:
    """Compare a candidate payload against a pre-inferred SchemaNode."""
    base_node = _validate_schema_node(schema)
    cand_node = infer_schema(
        candidate,
        strict_numbers=strict_numbers,
        check_formats=check_formats,
    )
    compiled_ignores = [_tokenize_path(p) for p in ignore_paths]
    changes: list[DriftChange] = []
    _diff_nodes(
        base_node,
        cand_node,
        "$",
        compiled_ignores,
        check_formats,
        ignore_empty_arrays,
        allow_extra_fields,
        changes,
    )
    changes.sort(key=lambda c: (c.path, c.kind))
    if detect_renames:
        changes = _annotate_rename_hints(changes)
    breaking = sum(1 for c in changes if c.severity == "breaking")
    warning = sum(1 for c in changes if c.severity == "warning")
    non_breaking = sum(1 for c in changes if c.severity == "non_breaking")
    summary = DriftSummary(
        total=len(changes),
        breaking=breaking,
        warning=warning,
        non_breaking=non_breaking,
    )
    return DriftReport(
        has_drift=len(changes) > 0,
        has_breaking=breaking > 0,
        summary=summary,
        changes=tuple(changes),
    )


def diff(
    baseline: Any,
    candidate: Any,
    *,
    ignore_paths: Sequence[str] = (),
    strict_numbers: bool = False,
    check_formats: bool = False,
    ignore_empty_arrays: bool = True,
    allow_extra_fields: bool = True,
    detect_renames: bool = False,
) -> DriftReport:
    """Infer schema from baseline and detect drift in candidate."""
    schema = infer_schema(
        baseline,
        strict_numbers=strict_numbers,
        check_formats=check_formats,
    )
    return diff_schema(
        schema,
        candidate,
        ignore_paths=ignore_paths,
        strict_numbers=strict_numbers,
        check_formats=check_formats,
        ignore_empty_arrays=ignore_empty_arrays,
        allow_extra_fields=allow_extra_fields,
        detect_renames=detect_renames,
    )


def _escape_md(text: str) -> str:
    return text.replace("|", "\\|")


def format_report(
    report: DriftReport,
    format: ReportFormat = "text",
) -> str:
    """Format a DriftReport as 'text', 'markdown', or 'json'."""
    if format == "json":
        return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
    if format == "text":
        if not report.changes:
            return "No schema drift detected."
        s = report.summary
        lines = [
            f"Schema drift detected: {s.total} change(s) "
            f"({s.breaking} breaking, {s.warning} warning, {s.non_breaking} non-breaking)"
        ]
        for change in report.changes:
            line = f"  [{change.severity.upper()}] {change.kind}: {change.message}"
            if change.hint is not None:
                line += f" (hint: {change.hint})"
            lines.append(line)
        return "\n".join(lines)
    if format == "markdown":
        if not report.changes:
            return "### JSON Drift Report\n\nNo schema drift detected."
        s = report.summary
        lines = [
            "### JSON Drift Report",
            "",
            f"- **Total:** {s.total} (**Breaking:** {s.breaking}, **Warning:** {s.warning}, **Non-breaking:** {s.non_breaking})",
            "",
            "| Severity | Kind | Path | Message |",
            "| --- | --- | --- | --- |",
        ]
        for change in report.changes:
            msg = change.message
            if change.hint is not None:
                msg += f" *(hint: {change.hint})*"
            lines.append(
                f"| `{change.severity}` | `{change.kind}` | `{_escape_md(change.path)}` | {_escape_md(msg)} |"
            )
        return "\n".join(lines)
    raise ValueError(f"Unsupported report format: {format!r}")
