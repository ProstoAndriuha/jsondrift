#!/usr/bin/env python3
"""Verify byte-for-byte parity between Python and TypeScript jsondrift implementations."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = ROOT / "fixtures"
TS_ENTRY = ROOT / "packages" / "typescript" / "dist" / "index.js"

NODE_RUNNER = r"""
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [entryPath, ...fixturePaths] = process.argv.slice(1);
const mod = await import(pathToFileURL(entryPath).href);

const results = {};
for (const fpath of fixturePaths) {
  const cases = JSON.parse(readFileSync(fpath, "utf-8"));
  for (const c of cases) {
    const opts = c.options ?? {};
    const report =
      c.samples !== undefined
        ? mod.diffSchema(mod.inferSchemaFromSamples(c.samples, opts), c.candidate, opts)
        : mod.diff(c.baseline, c.candidate, opts);
    results[`${fpath}::${c.name}`] = {
      report,
      text: mod.formatReport(report, "text"),
      markdown: mod.formatReport(report, "markdown"),
      json: mod.formatReport(report, "json"),
      github: mod.formatReport(report, "github"),
    };
  }
}
process.stdout.write(JSON.stringify(results));
"""


def main() -> int:
    sys.path.insert(0, str(ROOT / "packages" / "python" / "src"))
    from jsondrift import diff, diff_schema, format_report, infer_schema_from_samples

    fixture_paths = [
        str(FIXTURES_DIR / "basic.json"),
        str(FIXTURES_DIR / "edge_cases.json"),
    ]

    proc = subprocess.run(
        ["node", "--input-type=module", "-e", NODE_RUNNER, str(TS_ENTRY), *fixture_paths],
        capture_output=True,
        text=True,
        check=True,
    )
    ts_results: dict[str, dict[str, Any]] = json.loads(proc.stdout)

    checked = 0
    for fpath in fixture_paths:
        cases = json.loads(Path(fpath).read_text(encoding="utf-8"))
        for case in cases:
            key = f"{fpath}::{case['name']}"
            opts = case.get("options", {})
            strict_numbers = opts.get("strict_numbers", False)
            check_formats = opts.get("check_formats", False)
            ignore_paths = opts.get("ignore_paths", ())
            ignore_empty_arrays = opts.get("ignore_empty_arrays", True)
            allow_extra_fields = opts.get("allow_extra_fields", True)

            if "samples" in case:
                schema = infer_schema_from_samples(
                    case["samples"],
                    strict_numbers=strict_numbers,
                    check_formats=check_formats,
                )
                py_report = diff_schema(
                    schema,
                    case["candidate"],
                    ignore_paths=ignore_paths,
                    strict_numbers=strict_numbers,
                    check_formats=check_formats,
                    ignore_empty_arrays=ignore_empty_arrays,
                    allow_extra_fields=allow_extra_fields,
                )
            else:
                py_report = diff(
                    case["baseline"],
                    case["candidate"],
                    ignore_paths=ignore_paths,
                    strict_numbers=strict_numbers,
                    check_formats=check_formats,
                    ignore_empty_arrays=ignore_empty_arrays,
                    allow_extra_fields=allow_extra_fields,
                )

            ts_entry = ts_results[key]
            py_dict = py_report.to_dict()
            assert py_dict == ts_entry["report"], f"Report mismatch on {key}"
            for fmt in ("text", "markdown", "json", "github"):
                py_fmt = format_report(py_report, fmt)  # type: ignore[arg-type]
                ts_fmt = ts_entry[fmt]
                assert py_fmt == ts_fmt, f"Format '{fmt}' mismatch on {key}:\nPY:\n{py_fmt}\nTS:\n{ts_fmt}"
            checked += 1

    print(f"Parity check PASSED: {checked} fixture cases matched byte-for-byte across Python and TypeScript (report + text/markdown/json/github).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
