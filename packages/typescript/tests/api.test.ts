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

  it("adds opt-in advisory rename hints without altering drift kinds or severity", () => {
    const off = diff({ price: 100.5 }, { pricex: 101.0 });
    expect(off.has_breaking).toBe(true);
    expect(off.changes.every((c) => !("hint" in c))).toBe(true);

    const on = diff({ price: 100.5 }, { pricex: 101.0 }, { detectRenames: true });
    const onSnake = diff({ price: 100.5 }, { pricex: 101.0 }, { detect_renames: true });
    expect(on).toEqual(onSnake);
    expect(on.has_breaking).toBe(true);
    expect(on.summary.total).toBe(2);
    expect(on.summary.breaking).toBe(1);
    expect(on.summary.non_breaking).toBe(1);

    const expectedHint = "possible rename: $.price -> $.pricex";
    expect(on.changes.map((c) => c.kind)).toEqual(["field_removed", "field_added"]);
    expect(on.changes.every((c) => c.hint === expectedHint)).toBe(true);
    expect(formatReport(on, "text")).toContain(`(hint: ${expectedHint})`);
    expect(formatReport(on, "markdown")).toContain(`*(hint: ${expectedHint})*`);
    expect(JSON.parse(formatReport(on, "json"))).toEqual(on);

    // Mismatched type, parent, and low similarity must not produce hints
    const diffType = diff({ price: 100 }, { pricex: "100" }, { detectRenames: true });
    expect(diffType.changes.every((c) => c.hint === undefined)).toBe(true);
    const diffParent = diff({ a: { price: 1 } }, { a: {}, pricex: 1 }, { detectRenames: true });
    expect(diffParent.changes.every((c) => c.hint === undefined)).toBe(true);
    const lowSim = diff({ user_id: 1 }, { item_id: 1 }, { detectRenames: true });
    expect(lowSim.changes.every((c) => c.hint === undefined)).toBe(true);

    const nested = diff({ quote: { price: 1.5 } }, { quote: { pricex: 2.5 } }, { detectRenames: true });
    expect(nested.changes.every((c) => c.hint === "possible rename: $.quote.price -> $.quote.pricex")).toBe(true);
  });
});
