import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCli } from "../src/cli-lib.js";

const tempDirs: string[] = [];

function makeFile(name: string, data: unknown): string {
  return makeRawFile(name, JSON.stringify(data));
}

function makeRawFile(name: string, content: string): string {
  const dir = mkdtempSync(join(tmpdir(), "jsondrift-test-"));
  tempDirs.push(dir);
  const filePath = join(dir, name);
  writeFileSync(filePath, content, "utf-8");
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

type QuietCase = {
  name: string;
  command: "diff" | "check" | "infer";
  candidate: string;
  flags: string[];
  exit_code: number;
};

const quietCases = JSON.parse(
  readFileSync(new URL("../../../fixtures/cli_quiet.json", import.meta.url), "utf-8"),
) as QuietCase[];

it.each(quietCases)("supports quiet mode: $name", (testCase) => {
  const base = makeFile("base.json", { id: 1 });
  const candidate = makeRawFile("candidate.json", testCase.candidate);
  const { command } = testCase;
  const cap = captureIo();
  let args: string[];
  if (command === "check") {
    const infer = captureIo();
    expect(runCli(["infer", base], infer.io)).toBe(0);
    const schema = makeRawFile("schema.json", infer.out.join("\n"));
    args = [schema, candidate];
  } else {
    args = command === "infer" ? [candidate] : [base, candidate];
  }

  const normal = captureIo();
  const normalFlags = testCase.flags.filter((flag) => flag !== "-q" && flag !== "--quiet");
  expect(runCli([command, ...args, ...normalFlags], normal.io)).toBe(testCase.exit_code);

  expect(runCli([command, ...args, ...testCase.flags], cap.io)).toBe(testCase.exit_code);
  expect(cap.out).toEqual([]);
  expect(cap.err).toEqual(normal.err);
  if (testCase.exit_code === 2) {
    expect(cap.err[0]).toContain("jsondrift error:");
  } else {
    expect(normal.out).not.toEqual([]);
    expect(cap.err).toEqual([]);
  }
});

it("emits opt-in rename hints only when --detect-renames is passed", () => {
  const base = makeFile("rename-base.json", { price: 100.5 });
  const cand = makeFile("rename-cand.json", { pricex: 101.0 });

  const off = captureIo();
  expect(runCli(["diff", base, cand, "--format", "json"], off.io)).toBe(1);
  const offReport = JSON.parse(off.out.join("\n")) as { changes: Record<string, unknown>[] };
  expect(offReport.changes.every((c) => !("hint" in c))).toBe(true);

  const on = captureIo();
  expect(runCli(["diff", base, cand, "--detect-renames", "--format", "json"], on.io)).toBe(1);
  const onReport = JSON.parse(on.out.join("\n")) as {
    changes: { kind: string; hint?: string }[];
  };
  expect(onReport.changes.map((c) => c.kind)).toEqual(["field_removed", "field_added"]);
  expect(onReport.changes.every((c) => c.hint === "possible rename: $.price -> $.pricex")).toBe(true);
});
