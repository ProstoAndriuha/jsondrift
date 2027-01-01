import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { diff, diffSchema, inferSchemaFromSamples, toOpenApiComponents, type DiffOptions, type DriftReport } from "../src/index.js";

interface FixtureCase {
  name: string;
  baseline?: unknown;
  samples?: unknown[];
  candidate: unknown;
  options?: DiffOptions;
  expected: DriftReport;
}

const HERE = dirname(fileURLToPath(import.meta.url));
const FIXTURES_DIR = resolve(HERE, "../../../fixtures");

function loadCases(filename: string): FixtureCase[] {
  return JSON.parse(readFileSync(resolve(FIXTURES_DIR, filename), "utf-8")) as FixtureCase[];
}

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
      });
    }
  });
}

describe("OpenAPI 3.1 components", () => {
  const cases: { name: string; samples: unknown[]; options: DiffOptions; expected: unknown }[] =
    JSON.parse(readFileSync(resolve(FIXTURES_DIR, "openapi.json"), "utf-8"));

  for (const c of cases) {
    it(c.name, () => {
      const schema = inferSchemaFromSamples(c.samples, c.options);
      expect(toOpenApiComponents(schema, c.name)).toEqual({
        components: { schemas: { [c.name]: c.expected } },
      });
    });
  }

  it("uses a default name and rejects invalid names", () => {
    const schema = inferSchemaFromSamples([null]);
    expect(toOpenApiComponents(schema)).toEqual({ components: { schemas: { Payload: { type: "null" } } } });
    for (const name of ["", "nested/name", "bad name", "bad\n"]) {
      expect(() => toOpenApiComponents(schema, name)).toThrow(RangeError);
    }
  });
});
