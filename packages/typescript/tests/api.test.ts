import { describe, expect, it } from "vitest";
import {
  diff,
  diffSchema,
  formatReport,
  inferSchema,
  inferSchemaFromSamples,
} from "../src/index.js";

describe("jsondrift TypeScript API", () => {
  it("supports camelCase and snake_case options and rejects conflicting pairs", () => {
    const base = { count: 1, debug: "x", extra: 1 };
    const cand = { count: 1.5, debug: 99, extra: 1, added: true };

    const r1 = diff(base, cand, {
      strictNumbers: true,
      ignorePaths: ["$.debug"],
      allowExtraFields: false,
    });
    const r2 = diff(base, cand, {
      strict_numbers: true,
      ignore_paths: ["$.debug"],
      allow_extra_fields: false,
    });
    expect(r1).toEqual(r2);
    expect(r1.summary.breaking).toBe(2);

    expect(() =>
      diff(base, cand, { strictNumbers: true, strict_numbers: false }),
    ).toThrow(RangeError);
    expect(() =>
      diff(base, cand, { ignorePaths: ["a"], ignore_paths: ["b"] }),
    ).toThrow(RangeError);
  });

  it("rejects non-finite numbers and non-JSON values", () => {
    for (const bad of [Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY]) {
      expect(() => inferSchema(bad)).toThrow(RangeError);
      expect(() => diff({ a: 1 }, { a: bad })).toThrow(RangeError);
    }
    expect(() => inferSchema(undefined)).toThrow(RangeError);
    expect(() => inferSchema([undefined])).toThrow(RangeError);
    expect(() => inferSchema(new Set([1, 2]))).toThrow(RangeError);
    expect(() => inferSchema(() => 1)).toThrow(RangeError);
    expect(() => inferSchemaFromSamples([])).toThrow(RangeError);
  });

  it("skips undefined object properties like JSON.stringify", () => {
    const r = diff({ a: 1, b: undefined }, { a: 2 });
    expect(r.has_drift).toBe(false);
  });

  it("validates schema and report format", () => {
    expect(() => diffSchema({ bad: true } as never, {})).toThrow(RangeError);
    const clean = diff({ a: 1 }, { a: 2 });
    expect(() => formatReport(clean, "xml" as never)).toThrow(RangeError);
  });

  it("formats text, markdown, and json reports", () => {
    const clean = diff({ a: 1 }, { a: 2 });
    expect(formatReport(clean, "text")).toBe("No schema drift detected.");
    expect(formatReport(clean, "markdown")).toBe(
      "### JSON Drift Report\n\nNo schema drift detected.",
    );
    expect(JSON.parse(formatReport(clean, "json"))).toEqual(clean);

    const drifted = diff({ "a|b": 1, c: "x" }, { "a|b": "1" });
    const text = formatReport(drifted, "text");
    expect(text).toContain("Schema drift detected: 2 change(s) (2 breaking, 0 warning, 0 non-breaking)");
    expect(text).toContain("[BREAKING] type_changed:");
    expect(text).toContain("[BREAKING] field_removed:");

    const md = formatReport(drifted, "markdown");
    expect(md).toContain("| Severity | Kind | Path | Message |");
    expect(md).toContain("a\\|b");
  });
});
