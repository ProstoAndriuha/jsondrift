import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, expect, it, vi } from "vitest";
import { runCli } from "../src/cli-lib.js";

const stdin = vi.hoisted(() => ({ value: "" }));
vi.mock("node:fs", async (importOriginal) => {
  const actual = await importOriginal<typeof import("node:fs")>();
  return {
    ...actual,
    readFileSync: (...args: Parameters<typeof actual.readFileSync>) =>
      args[0] === 0 ? stdin.value : actual.readFileSync(...args),
  };
});

type StdinCase = {
  name: string;
  side: string;
  stdin: string;
  other: unknown;
  exit_code: number;
};
const cases = JSON.parse(
  readFileSync(new URL("../../../fixtures/cli_stdin.json", import.meta.url), "utf-8"),
) as StdinCase[];
const tempDirs: string[] = [];
afterEach(() => {
  for (const dir of tempDirs.splice(0)) rmSync(dir, { recursive: true, force: true });
});

it.each(cases)("diff stdin: $name", (testCase) => {
  const dir = mkdtempSync(join(tmpdir(), "jsondrift-stdin-"));
  tempDirs.push(dir);
  const other = join(dir, "other.json");
  writeFileSync(other, JSON.stringify(testCase.other), "utf-8");
  stdin.value = testCase.stdin;
  const inputs = testCase.side === "baseline" ? ["-", other] : [other, "-"];
  const stdout: string[] = [];
  const stderr: string[] = [];
  expect(runCli(["diff", ...inputs, "--format", "json"], {
    stdout: (value) => stdout.push(value), stderr: (value) => stderr.push(value),
  })).toBe(testCase.exit_code);
  if (testCase.exit_code === 2) {
    expect(stdout).toEqual([]);
    expect(stderr.join("\n")).toContain("jsondrift error:");
  } else {
    expect(stderr).toEqual([]);
    expect(JSON.parse(stdout.join("\n")).has_breaking).toBe(testCase.exit_code === 1);
  }
});
