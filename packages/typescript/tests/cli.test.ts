import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCli } from "../src/cli-lib.js";

const tempDirs: string[] = [];

function makeFile(name: string, data: unknown): string {
  const dir = mkdtempSync(join(tmpdir(), "jsondrift-test-"));
  tempDirs.push(dir);
  const filePath = join(dir, name);
  writeFileSync(filePath, JSON.stringify(data), "utf-8");
  return filePath;
}

function captureIo() {
  const out: string[] = [];
  const err: string[] = [];
  return {
    out,
    err,
    io: {
      stdout: (s: string) => out.push(s),
      stderr: (s: string) => err.push(s),
    },
  };
}

afterEach(() => {
  while (tempDirs.length > 0) {
    const dir = tempDirs.pop()!;
    rmSync(dir, { recursive: true, force: true });
  }
});

describe("jsondrift CLI", () => {
  it("handles diff, fail-on, infer, check, and errors", () => {
    const base = makeFile("base.json", { id: 1, debug: 1 });
    const ok = makeFile("ok.json", { id: 2, debug: 2 });
    const warn = makeFile("warn.json", { id: 2, debug: "x", extra: true });

    const cap1 = captureIo();
    expect(runCli(["diff", base, ok], cap1.io)).toBe(0);
    expect(cap1.out[0]).toBe("No schema drift detected.");

    const cap2 = captureIo();
    expect(runCli(["diff", base, warn, "--ignore", "$.debug", "--fail-on", "breaking"], cap2.io)).toBe(0);

    const cap3 = captureIo();
    expect(runCli(["diff", base, warn, "--ignore", "$.debug", "--fail-on", "any"], cap3.io)).toBe(1);

    const s1 = makeFile("s1.json", { id: 1, bio: null });
    const s2 = makeFile("s2.json", { id: 2, bio: "hi" });
    const cap4 = captureIo();
    expect(runCli(["infer", s1, s2, "--strict-numbers"], cap4.io)).toBe(0);
    const schemaPath = makeFile("schema.json", JSON.parse(cap4.out.join("\n")));

    const candBad = makeFile("bad.json", { id: 3.5, bio: "ok" });
    const cap5 = captureIo();
    expect(runCli(["check", schemaPath, candBad, "--strict-numbers", "--format", "json"], cap5.io)).toBe(1);
    const parsed = JSON.parse(cap5.out.join("\n")) as { has_breaking: boolean };
    expect(parsed.has_breaking).toBe(true);

    const cap6 = captureIo();
    expect(runCli(["diff", "/nonexistent/a.json", "/nonexistent/b.json"], cap6.io)).toBe(2);
    expect(cap6.err[0]).toContain("jsondrift error:");
  });

  it("suppresses $.items[*].debug only when --ignore is set", () => {
    const base = makeFile("items-base.json", {
      items: [
        { id: 1, debug: { ms: 10 } },
        { id: 2, debug: { ms: 20 } },
      ],
    });
    const cand = makeFile("items-cand.json", {
      items: [
        { id: 1, debug: 999 },
        { id: 2, debug: 999 },
      ],
    });

    const reported = captureIo();
    expect(runCli(["diff", base, cand, "--format", "json"], reported.io)).toBe(1);
    const reportedBody = JSON.parse(reported.out.join("\n")) as {
      has_breaking: boolean;
      changes: { path: string }[];
    };
    expect(reportedBody.has_breaking).toBe(true);
    expect(reportedBody.changes.map((change) => change.path)).toEqual(["$.items[*].debug"]);

    const ignored = captureIo();
    expect(
      runCli(["diff", base, cand, "--ignore", "$.items[*].debug", "--format", "json"], ignored.io),
    ).toBe(0);
    const ignoredBody = JSON.parse(ignored.out.join("\n")) as {
      has_drift: boolean;
      has_breaking: boolean;
      changes: unknown[];
    };
    expect(ignoredBody.has_drift).toBe(false);
    expect(ignoredBody.has_breaking).toBe(false);
    expect(ignoredBody.changes).toEqual([]);
  });

  it("suppresses $..timestamp at every depth only when --ignore is set", () => {
    const base = makeFile("ts-base.json", {
      a: { b: { timestamp: "2026-01-01" } },
      timestamp: "2026-01-01",
      keep: 1,
    });
    const cand = makeFile("ts-cand.json", {
      a: { b: { timestamp: 1700000000 } },
      timestamp: 1700000000,
      keep: 1,
    });

    const reported = captureIo();
    expect(runCli(["diff", base, cand, "--format", "json"], reported.io)).toBe(1);
    const reportedBody = JSON.parse(reported.out.join("\n")) as {
      has_breaking: boolean;
      changes: { path: string }[];
    };
    expect(reportedBody.has_breaking).toBe(true);
    expect(reportedBody.changes.map((change) => change.path)).toEqual([
      "$.a.b.timestamp",
      "$.timestamp",
    ]);

    const ignored = captureIo();
    expect(
      runCli(["diff", base, cand, "--ignore", "$..timestamp", "--format", "json"], ignored.io),
    ).toBe(0);
    const ignoredBody = JSON.parse(ignored.out.join("\n")) as {
      has_drift: boolean;
      has_breaking: boolean;
      changes: unknown[];
    };
    expect(ignoredBody.has_drift).toBe(false);
    expect(ignoredBody.has_breaking).toBe(false);
    expect(ignoredBody.changes).toEqual([]);
  });
});
