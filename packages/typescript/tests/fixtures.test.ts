import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { diff, diffSchema, formatReport, inferSchemaFromSamples, type DiffOptions, type DriftReport } from "../src/index.js";

interface FixtureCase {
  name: string;
  baseline?: unknown;
  samples?: unknown[];
  candidate: unknown;
  options?: DiffOptions;
  expected: DriftReport;
  github?: string;
}

const HERE = dirname(fileURLToPath(import.meta.url));
const FIXTURES_DIR = resolve(HERE, "../../../fixtures");

function loadCases(filename: string): FixtureCase[] {
  return JSON.parse(readFileSync(resolve(FIXTURES_DIR, filename), "utf-8")) as FixtureCase[];
}

it("keeps raw CR and LF in a GitHub annotation on one line", () => {
  const report: DriftReport = {
    has_drift: true,
    has_breaking: true,
    summary: { total: 1, breaking: 1, warning: 0, non_breaking: 0 },
    changes: [
      {
        path: "$.id",
        kind: "field_removed",
        severity: "breaking",
        expected: "string",
        actual: null,
        message: "100% missing\rfield: id\nexpected: string",
      },
    ],
  };
  expect(formatReport(report, "github")).toBe("::error::100%25 missing%0Dfield: id%0Aexpected: string");
});

for (const filename of ["basic.json", "edge_cases.json"] as const) {
  const cases = loadCases(filename);
  describe(`shared fixtures: ${filename}`, () => {
    for (const c of cases) {
      it(c.name, () => {
        const opts = c.options ?? {};
        const report =
          c.samples !== undefined
            ? diffSchema(inferSchemaFromSamples(c.samples, opts), c.candidate, opts)
            : diff(c.baseline, c.candidate, opts);
        expect(report).toEqual(c.expected);
        if (c.github !== undefined) expect(formatReport(report, "github")).toBe(c.github);
      });
    }
  });
}
