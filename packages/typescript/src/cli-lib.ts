import { readFileSync } from "node:fs";
import process from "node:process";
import {
  diff,
  diffSchema,
  formatReport,
  inferSchemaFromSamples,
  type DriftReport,
  type ReportFormat,
  type SchemaNode,
} from "./core.js";

type FailOn = "breaking" | "warning" | "any" | "none";

function loadJson(filePath: string): unknown {
  const content =
    filePath === "-" ? readFileSync(0, "utf-8") : readFileSync(filePath, "utf-8");
  return JSON.parse(content) as unknown;
}

function shouldFail(report: DriftReport, failOn: FailOn): boolean {
  if (failOn === "none") return false;
  if (failOn === "breaking") return report.has_breaking;
  if (failOn === "warning") return report.summary.breaking > 0 || report.summary.warning > 0;
  return report.has_drift;
}

function usage(): string {
  return [
    "Usage:",
    "  jsondrift diff <baseline> <candidate> [options]",
    "  jsondrift infer <sample1> [sample2 ...] [--strict-numbers] [--check-formats] [--quiet]",
    "  jsondrift check <schema> <candidate> [options]",
    "",
    "Options:",
    "  --ignore <path>              JSON path pattern to ignore (repeatable)",
    "  --strict-numbers             Distinguish integer from number",
    "  --check-formats              Detect string formats",
    "  --no-ignore-empty-arrays     Report empty/populated array transitions",
    "  --disallow-extra-fields      Treat newly added fields as breaking",
    "  --detect-renames             Add advisory possible-rename hints",
    "  --fail-on <mode>             breaking | warning | any | none (default: breaking)",
    "  --format <fmt>               text | markdown | json | github (default: text)",
    "  -q, --quiet                  Suppress normal output; still show errors",
  ].join("\n");
}

export function runCli(
  argv: readonly string[],
  io: { stdout: (s: string) => void; stderr: (s: string) => void } = {
    stdout: (s) => process.stdout.write(`${s}\n`),
    stderr: (s) => process.stderr.write(`${s}\n`),
  },
): number {
  if (argv.length === 0 || argv[0] === "-h" || argv[0] === "--help") {
    io.stdout(usage());
    return 0;
  }

  const command = argv[0];
  if (command !== "diff" && command !== "infer" && command !== "check") {
    io.stderr(`jsondrift error: unknown command '${command}'`);
    return 2;
  }

  const positionals: string[] = [];
  const ignorePaths: string[] = [];
  let strictNumbers = false;
  let checkFormats = false;
  let ignoreEmptyArrays = true;
  let allowExtraFields = true;
  let detectRenames = false;
  let failOn: FailOn = "breaking";
  let format: ReportFormat = "text";
  let quiet = false;

  for (let i = 1; i < argv.length; i += 1) {
    const arg = argv[i]!;
    if (arg === "-q" || arg === "--quiet") {
      quiet = true;
    } else if (arg === "--strict-numbers") {
      strictNumbers = true;
    } else if (arg === "--check-formats") {
      checkFormats = true;
    } else if (arg === "--no-ignore-empty-arrays") {
      ignoreEmptyArrays = false;
    } else if (arg === "--disallow-extra-fields") {
      allowExtraFields = false;
    } else if (arg === "--detect-renames") {
      detectRenames = true;
    } else if (arg === "--ignore") {
      const next = argv[++i];
      if (next === undefined) {
        io.stderr("jsondrift error: --ignore requires a value");
        return 2;
      }
      ignorePaths.push(next);
    } else if (arg === "--fail-on") {
      const next = argv[++i];
      if (next !== "breaking" && next !== "warning" && next !== "any" && next !== "none") {
        io.stderr(`jsondrift error: invalid --fail-on value '${String(next)}'`);
        return 2;
      }
      failOn = next;
    } else if (arg === "--format") {
      const next = argv[++i];
      if (next !== "text" && next !== "markdown" && next !== "json" && next !== "github") {
        io.stderr(`jsondrift error: invalid --format value '${String(next)}'`);
        return 2;
      }
      format = next;
    } else if (arg.startsWith("-") && arg !== "-") {
      io.stderr(`jsondrift error: unknown option '${arg}'`);
      return 2;
    } else {
      positionals.push(arg);
    }
  }

  try {
    if (command === "infer") {
      if (positionals.length < 1) {
        io.stderr("jsondrift error: infer requires at least one sample file");
        return 2;
      }
      const samples = positionals.map((p) => loadJson(p));
      const schema = inferSchemaFromSamples(samples, { strictNumbers, checkFormats });
      if (!quiet) io.stdout(JSON.stringify(schema, null, 2));
      return 0;
    }

    if (positionals.length !== 2) {
      io.stderr(`jsondrift error: ${command} requires exactly 2 file arguments`);
      return 2;
    }

    const first = loadJson(positionals[0]!);
    const candidate = loadJson(positionals[1]!);
    const diffOpts = {
      ignorePaths,
      strictNumbers,
      checkFormats,
      ignoreEmptyArrays,
      allowExtraFields,
      detectRenames,
    };

    const report =
      command === "diff"
        ? diff(first, candidate, diffOpts)
        : diffSchema(first as SchemaNode, candidate, diffOpts);

    if (!quiet) io.stdout(formatReport(report, format));
    return shouldFail(report, failOn) ? 1 : 0;
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    io.stderr(`jsondrift error: ${msg}`);
    return 2;
  }
}
