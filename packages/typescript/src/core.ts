export type Severity = "breaking" | "warning" | "non_breaking";

export type ChangeKind =
  | "field_removed"
  | "field_added"
  | "became_optional"
  | "type_changed"
  | "became_null"
  | "became_non_null"
  | "format_changed"
  | "array_emptied"
  | "array_populated";

export type ReportFormat = "text" | "markdown" | "json";

export type SchemaNode =
  | { type: "null" }
  | { type: "boolean" }
  | { type: "integer" }
  | { type: "number" }
  | { type: "string"; format?: string }
  | { type: "array"; items: SchemaNode | null }
  | { type: "object"; fields: Record<string, SchemaNode>; optional: string[] }
  | { type: "union"; variants: SchemaNode[] };

export interface InferOptions {
  strictNumbers?: boolean;
  strict_numbers?: boolean;
  checkFormats?: boolean;
  check_formats?: boolean;
}

export interface DiffOptions extends InferOptions {
  ignorePaths?: readonly string[];
  ignore_paths?: readonly string[];
  ignoreEmptyArrays?: boolean;
  ignore_empty_arrays?: boolean;
  allowExtraFields?: boolean;
  allow_extra_fields?: boolean;
  detectRenames?: boolean;
  detect_renames?: boolean;
}

export interface DriftChange {
  path: string;
  kind: ChangeKind;
  severity: Severity;
  expected: string | null;
  actual: string | null;
  message: string;
  hint?: string;
}

export interface DriftSummary {
  total: number;
  breaking: number;
  warning: number;
  non_breaking: number;
}

export interface DriftReport {
  has_drift: boolean;
  has_breaking: boolean;
  summary: DriftSummary;
  changes: DriftChange[];
}

const IDENT_RE = /^[A-Za-z_][A-Za-z0-9_]*$/;

const FORMAT_PATTERNS: ReadonlyArray<readonly [string, RegExp]> = [
  ["uuid", /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/],
  ["iso-datetime", /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?$/],
  ["iso-date", /^\d{4}-\d{2}-\d{2}$/],
  ["uri", /^https?:\/\/[^\s/$.?#].[^\s]*$/],
  ["email", /^[^\s@]+@[^\s@]+\.[^\s@]+$/],
];

function compareCodePoints(a: string, b: string): number {
  let ia = 0;
  let ib = 0;
  while (ia < a.length && ib < b.length) {
    const ca = a.codePointAt(ia)!;
    const cb = b.codePointAt(ib)!;
    if (ca !== cb) {
      return ca < cb ? -1 : 1;
    }
    ia += ca > 0xffff ? 2 : 1;
    ib += cb > 0xffff ? 2 : 1;
  }
  if (ia < a.length) return 1;
  if (ib < b.length) return -1;
  return 0;
}

function sortStrings(items: Iterable<string>): string[] {
  return Array.from(items).sort(compareCodePoints);
}

function resolveBoolOption(
  camel: boolean | undefined,
  snake: boolean | undefined,
  defaultValue: boolean,
  name: string,
): boolean {
  if (camel !== undefined && snake !== undefined && camel !== snake) {
    throw new RangeError(`Conflicting values for option '${name}'`);
  }
  return camel ?? snake ?? defaultValue;
}

function resolveArrayOption(
  camel: readonly string[] | undefined,
  snake: readonly string[] | undefined,
  name: string,
): readonly string[] {
  if (camel !== undefined && snake !== undefined) {
    const same =
      camel.length === snake.length && camel.every((item, idx) => item === snake[idx]);
    if (!same) {
      throw new RangeError(`Conflicting values for option '${name}'`);
    }
  }
  return camel ?? snake ?? [];
}

function detectStringFormat(value: string): string | undefined {
  for (const [fmtName, pattern] of FORMAT_PATTERNS) {
    if (pattern.test(value)) {
      return fmtName;
    }
  }
  return undefined;
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return false;
  }
  const tag = Object.prototype.toString.call(value);
  if (tag !== "[object Object]") {
    return false;
  }
  const proto = Object.getPrototypeOf(value);
  return proto === null || proto === Object.prototype;
}

function inferNode(value: unknown, strictNumbers: boolean, checkFormats: boolean): SchemaNode {
  if (value === null) {
    return { type: "null" };
  }
  if (typeof value === "boolean") {
    return { type: "boolean" };
  }
  if (typeof value === "number") {
    if (!Number.isFinite(value)) {
      throw new RangeError(`Non-finite number is not valid JSON: ${String(value)}`);
    }
    if (strictNumbers && Number.isInteger(value)) {
      return { type: "integer" };
    }
    return { type: "number" };
  }
  if (typeof value === "string") {
    if (checkFormats) {
      const fmt = detectStringFormat(value);
      if (fmt !== undefined) {
        return { type: "string", format: fmt };
      }
    }
    return { type: "string" };
  }
  if (Array.isArray(value)) {
    if (value.length === 0) {
      return { type: "array", items: null };
    }
    let merged = inferNode(value[0], strictNumbers, checkFormats);
    for (let i = 1; i < value.length; i += 1) {
      const nextNode = inferNode(value[i], strictNumbers, checkFormats);
      merged = mergeSchemas(merged, nextNode);
    }
    return { type: "array", items: merged };
  }
  if (isPlainObject(value)) {
    const fields: Record<string, SchemaNode> = {};
    for (const key of sortStrings(Object.keys(value))) {
      const prop = value[key];
      if (prop === undefined) {
        continue;
      }
      fields[key] = inferNode(prop, strictNumbers, checkFormats);
    }
    return { type: "object", fields, optional: [] };
  }
  throw new RangeError(
    `Unsupported non-JSON value of type ${value === undefined ? "undefined" : typeof value}`,
  );
}

/** Infer a SchemaNode AST from a single JSON-compatible value. */
export function inferSchema(value: unknown, options: InferOptions = {}): SchemaNode {
  const strictNumbers = resolveBoolOption(
    options.strictNumbers,
    options.strict_numbers,
    false,
    "strictNumbers",
  );
  const checkFormats = resolveBoolOption(
    options.checkFormats,
    options.check_formats,
    false,
    "checkFormats",
  );
  return inferNode(value, strictNumbers, checkFormats);
}

/** Infer a unified SchemaNode from one or more JSON-compatible samples. */
export function inferSchemaFromSamples(
  samples: readonly unknown[],
  options: InferOptions = {},
): SchemaNode {
  if (samples.length === 0) {
    throw new RangeError("samples must contain at least one value");
  }
  const strictNumbers = resolveBoolOption(
    options.strictNumbers,
    options.strict_numbers,
    false,
    "strictNumbers",
  );
  const checkFormats = resolveBoolOption(
    options.checkFormats,
    options.check_formats,
    false,
    "checkFormats",
  );
  let merged = inferNode(samples[0], strictNumbers, checkFormats);
  for (let i = 1; i < samples.length; i += 1) {
    merged = mergeSchemas(merged, inferNode(samples[i], strictNumbers, checkFormats));
  }
  return merged;
}

function openApiSchema(node: SchemaNode): Record<string, unknown> {
  switch (node.type) {
    case "object": {
      const names = sortStrings(Object.keys(node.fields));
      const optional = new Set(node.optional);
      const required = names.filter((name) => !optional.has(name));
      const properties = Object.fromEntries(
        names.map((name) => [name, openApiSchema(node.fields[name]!)]),
      );
      return { type: "object", properties, ...(required.length ? { required } : {}) };
    }
    case "array":
      return { type: "array", items: node.items === null ? {} : openApiSchema(node.items) };
    case "union":
      return { anyOf: node.variants.map(openApiSchema) };
    case "string":
      return node.format
        ? { type: "string", "x-jsondrift-format": node.format }
        : { type: "string" };
    default:
      return { type: node.type };
  }
}

/** Wrap an inferred schema in an OpenAPI 3.1 components fragment. */
export function toOpenApiComponents(schema: SchemaNode, name = "Payload") {
  if (typeof name !== "string" || !name || /[^a-zA-Z0-9._-]/.test(name)) {
    throw new RangeError("Invalid OpenAPI component name");
  }
  return { components: { schemas: { [name]: openApiSchema(schema) } } };
}

function flattenVariants(node: SchemaNode): SchemaNode[] {
  if (node.type === "union") {
    const out: SchemaNode[] = [];
    for (const variant of node.variants) {
      out.push(...flattenVariants(variant));
    }
    return out;
  }
  return [node];
}

function mergeSameType(a: SchemaNode, b: SchemaNode): SchemaNode {
  if (a.type === "null" || a.type === "boolean" || a.type === "integer" || a.type === "number") {
    return { type: a.type };
  }
  if (a.type === "string" && b.type === "string") {
    if (a.format !== undefined && a.format === b.format) {
      return { type: "string", format: a.format };
    }
    return { type: "string" };
  }
  if (a.type === "array" && b.type === "array") {
    if (a.items === null && b.items === null) {
      return { type: "array", items: null };
    }
    if (a.items === null) {
      return { type: "array", items: b.items };
    }
    if (b.items === null) {
      return { type: "array", items: a.items };
    }
    return { type: "array", items: mergeSchemas(a.items, b.items) };
  }
  if (a.type === "object" && b.type === "object") {
    const optA = new Set(a.optional);
    const optB = new Set(b.optional);
    const allKeys = sortStrings(new Set([...Object.keys(a.fields), ...Object.keys(b.fields)]));
    const fields: Record<string, SchemaNode> = {};
    const optional: string[] = [];
    for (const key of allKeys) {
      const fa = a.fields[key];
      const fb = b.fields[key];
      if (fa !== undefined && fb !== undefined) {
        fields[key] = mergeSchemas(fa, fb);
        if (optA.has(key) || optB.has(key)) {
          optional.push(key);
        }
      } else if (fa !== undefined) {
        fields[key] = fa;
        optional.push(key);
      } else if (fb !== undefined) {
        fields[key] = fb;
        optional.push(key);
      }
    }
    return { type: "object", fields, optional };
  }
  throw new RangeError(`Cannot merge incompatible node types: ${a.type} and ${b.type}`);
}

function mergeSchemas(a: SchemaNode, b: SchemaNode): SchemaNode {
  const byType = new Map<string, SchemaNode>();
  for (const variant of [...flattenVariants(a), ...flattenVariants(b)]) {
    const existing = byType.get(variant.type);
    if (existing !== undefined) {
      byType.set(variant.type, mergeSameType(existing, variant));
    } else {
      byType.set(variant.type, variant);
    }
  }
  const sortedVariants = sortStrings(byType.keys()).map((k) => byType.get(k)!);
  if (sortedVariants.length === 1) {
    return sortedVariants[0]!;
  }
  return { type: "union", variants: sortedVariants };
}

function formatType(node: SchemaNode): string {
  switch (node.type) {
    case "null":
    case "boolean":
    case "integer":
    case "number":
    case "object":
      return node.type;
    case "string":
      return node.format !== undefined ? `string(${node.format})` : "string";
    case "array":
      return node.items === null ? "array<unknown>" : `array<${formatType(node.items)}>`;
    case "union":
      return node.variants.map((v) => formatType(v)).join(" | ");
  }
}

function joinKey(parentPath: string, key: string): string {
  if (IDENT_RE.test(key)) {
    return `${parentPath}.${key}`;
  }
  return `${parentPath}[${JSON.stringify(key)}]`;
}

function tokenizePath(raw: string): string[] {
  let text = raw.trim();
  if (!text) {
    throw new RangeError("Path pattern cannot be empty");
  }
  if (!text.startsWith("$")) {
    text = `$.${text}`;
  }
  const tokens: string[] = ["$"];
  let i = 1;
  const n = text.length;
  while (i < n) {
    const ch = text[i]!;
    if (ch === ".") {
      if (i + 1 < n && text[i + 1] === ".") {
        tokens.push("**");
        i += 2;
      } else {
        i += 1;
      }
    } else if (ch === "[") {
      if (text.startsWith("[*]", i)) {
        tokens.push("[*]");
        i += 3;
      } else if (i + 1 < n && text[i + 1] === '"') {
        let j = i + 2;
        let escaped = false;
        while (j < n) {
          const c = text[j]!;
          if (escaped) {
            escaped = false;
          } else if (c === "\\") {
            escaped = true;
          } else if (c === '"') {
            break;
          }
          j += 1;
        }
        if (j >= n || j + 1 >= n || text[j + 1] !== "]") {
          throw new RangeError(`Invalid bracketed key in path: ${JSON.stringify(raw)}`);
        }
        const key = JSON.parse(text.slice(i + 1, j + 1)) as string;
        tokens.push(key);
        i = j + 2;
      } else {
        const end = text.indexOf("]", i + 1);
        if (end === -1) {
          throw new RangeError(`Unclosed bracket in path: ${JSON.stringify(raw)}`);
        }
        tokens.push(text.slice(i, end + 1));
        i = end + 1;
      }
    } else {
      const start = i;
      while (i < n && text[i] !== "." && text[i] !== "[") {
        i += 1;
      }
      tokens.push(text.slice(start, i));
    }
  }
  return tokens;
}

function matchPattern(patternTokens: readonly string[], pathTokens: readonly string[]): boolean {
  const plen = patternTokens.length;
  const slen = pathTokens.length;
  const memo = new Map<string, boolean>();

  function dp(pi: number, si: number): boolean {
    if (pi === plen) {
      return true;
    }
    const key = `${pi}:${si}`;
    const cached = memo.get(key);
    if (cached !== undefined) {
      return cached;
    }
    const tok = patternTokens[pi]!;
    let res = false;
    if (tok === "**") {
      if (dp(pi + 1, si)) {
        res = true;
      } else if (si < slen && dp(pi, si + 1)) {
        res = true;
      }
    } else if (si < slen) {
      if (tok === "*" || tok === pathTokens[si]) {
        res = dp(pi + 1, si + 1);
      }
    }
    memo.set(key, res);
    return res;
  }

  return dp(0, 0);
}

function isIgnored(path: string, compiledIgnores: readonly (readonly string[])[]): boolean {
  if (compiledIgnores.length === 0) {
    return false;
  }
  const pathTokens = tokenizePath(path);
  return compiledIgnores.some((pat) => matchPattern(pat, pathTokens));
}

function findVariant<T extends SchemaNode["type"]>(
  variants: readonly SchemaNode[],
  kind: T,
): Extract<SchemaNode, { type: T }> | undefined {
  return variants.find((v): v is Extract<SchemaNode, { type: T }> => v.type === kind);
}

function diffNodes(
  base: SchemaNode,
  cand: SchemaNode,
  path: string,
  compiledIgnores: readonly (readonly string[])[],
  checkFormats: boolean,
  ignoreEmptyArrays: boolean,
  allowExtraFields: boolean,
  changes: DriftChange[],
): void {
  if (isIgnored(path, compiledIgnores)) {
    return;
  }

  const baseVariants = flattenVariants(base);
  const candVariants = flattenVariants(cand);
  const baseTypes = new Set(baseVariants.map((v) => v.type));
  const candTypes = new Set(candVariants.map((v) => v.type));

  let isSubset = true;
  for (const t of candTypes) {
    if (!baseTypes.has(t)) {
      isSubset = false;
      break;
    }
  }

  if (!isSubset) {
    const expected = formatType(base);
    const actual = formatType(cand);
    if (!baseTypes.has("null") && candTypes.has("null")) {
      changes.push({
        path,
        kind: "became_null",
        severity: "breaking",
        expected,
        actual,
        message: `Value became null at ${path}: expected ${expected}, got ${actual}`,
      });
    } else if (baseTypes.size === 1 && baseTypes.has("null") && !(candTypes.size === 1 && candTypes.has("null"))) {
      changes.push({
        path,
        kind: "became_non_null",
        severity: "warning",
        expected: "null",
        actual,
        message: `Null field populated at ${path}: expected null, got ${actual}`,
      });
    } else {
      changes.push({
        path,
        kind: "type_changed",
        severity: "breaking",
        expected,
        actual,
        message: `Type changed at ${path}: expected ${expected}, got ${actual}`,
      });
    }
  }

  if (checkFormats) {
    const baseStr = findVariant(baseVariants, "string");
    const candStr = findVariant(candVariants, "string");
    if (baseStr !== undefined && candStr !== undefined && baseStr.format !== undefined) {
      if (candStr.format !== baseStr.format) {
        const expectedFmt = `string(${baseStr.format})`;
        const actualFmt = candStr.format !== undefined ? `string(${candStr.format})` : "string";
        changes.push({
          path,
          kind: "format_changed",
          severity: "warning",
          expected: expectedFmt,
          actual: actualFmt,
          message: `Format changed at ${path}: expected ${expectedFmt}, got ${actualFmt}`,
        });
      }
    }
  }

  const baseArr = findVariant(baseVariants, "array");
  const candArr = findVariant(candVariants, "array");
  if (baseArr !== undefined && candArr !== undefined) {
    if (baseArr.items === null && candArr.items !== null) {
      if (!ignoreEmptyArrays) {
        const actualArr = formatType(candArr);
        changes.push({
          path,
          kind: "array_populated",
          severity: "non_breaking",
          expected: "array<unknown>",
          actual: actualArr,
          message: `Empty array populated at ${path}: got ${actualArr}`,
        });
      }
    } else if (baseArr.items !== null && candArr.items === null) {
      if (!ignoreEmptyArrays) {
        const expectedArr = formatType(baseArr);
        changes.push({
          path,
          kind: "array_emptied",
          severity: "warning",
          expected: expectedArr,
          actual: "array<unknown>",
          message: `Array became empty at ${path}`,
        });
      }
    } else if (baseArr.items !== null && candArr.items !== null) {
      diffNodes(
        baseArr.items,
        candArr.items,
        `${path}[*]`,
        compiledIgnores,
        checkFormats,
        ignoreEmptyArrays,
        allowExtraFields,
        changes,
      );
    }
  }

  const baseObj = findVariant(baseVariants, "object");
  const candObj = findVariant(candVariants, "object");
  if (baseObj !== undefined && candObj !== undefined) {
    const bOpt = new Set(baseObj.optional ?? []);
    const cOpt = new Set(candObj.optional ?? []);
    const allKeys = sortStrings(
      new Set([...Object.keys(baseObj.fields), ...Object.keys(candObj.fields)]),
    );
    for (const key of allKeys) {
      const childPath = joinKey(path, key);
      if (isIgnored(childPath, compiledIgnores)) {
        continue;
      }
      const bField = baseObj.fields[key];
      const cField = candObj.fields[key];
      if (bField !== undefined && cField === undefined) {
        if (!bOpt.has(key)) {
          const expectedField = formatType(bField);
          changes.push({
            path: childPath,
            kind: "field_removed",
            severity: "breaking",
            expected: expectedField,
            actual: null,
            message: `Field removed at ${childPath} (was ${expectedField})`,
          });
        }
      } else if (bField === undefined && cField !== undefined) {
        const actualField = formatType(cField);
        const severity: Severity = allowExtraFields ? "non_breaking" : "breaking";
        changes.push({
          path: childPath,
          kind: "field_added",
          severity,
          expected: null,
          actual: actualField,
          message: `Field added at ${childPath} (${actualField})`,
        });
      } else if (bField !== undefined && cField !== undefined) {
        if (!bOpt.has(key) && cOpt.has(key)) {
          changes.push({
            path: childPath,
            kind: "became_optional",
            severity: "breaking",
            expected: formatType(bField),
            actual: formatType(cField),
            message: `Required field became optional at ${childPath}`,
          });
        }
        diffNodes(
          bField,
          cField,
          childPath,
          compiledIgnores,
          checkFormats,
          ignoreEmptyArrays,
          allowExtraFields,
          changes,
        );
      }
    }
  }
}

function splitParentAndKey(path: string): [string, string] | null {
  if (path.endsWith('"]')) {
    const idx = path.lastIndexOf('["');
    if (idx <= 0) return null;
    try {
      const key = JSON.parse(path.slice(idx + 1, -1)) as unknown;
      if (typeof key !== "string") return null;
      return [path.slice(0, idx), key];
    } catch {
      return null;
    }
  }
  const dot = path.lastIndexOf(".");
  if (dot <= 0) return null;
  const key = path.slice(dot + 1);
  if (!IDENT_RE.test(key)) return null;
  return [path.slice(0, dot), key];
}

function levenshtein(a: string, b: string): number {
  if (a === b) return 0;
  if (a.length === 0) return b.length;
  if (b.length === 0) return a.length;
  const aChars = Array.from(a);
  const bChars = Array.from(b);
  let prev = Array.from({ length: bChars.length + 1 }, (_, i) => i);
  for (let i = 1; i <= aChars.length; i += 1) {
    const curr: number[] = [i];
    const ca = aChars[i - 1]!;
    for (let j = 1; j <= bChars.length; j += 1) {
      const cost = ca === bChars[j - 1]! ? 0 : 1;
      curr.push(Math.min(curr[j - 1]! + 1, prev[j]! + 1, prev[j - 1]! + cost));
    }
    prev = curr;
  }
  return prev[bChars.length]!;
}

function renameSimilarity(a: string, b: string): number {
  const la = a.toLowerCase();
  const lb = b.toLowerCase();
  const maxLen = Math.max(Array.from(la).length, Array.from(lb).length);
  if (maxLen === 0) return 0;
  return 1 - levenshtein(la, lb) / maxLen;
}

function annotateRenameHints(changes: DriftChange[], threshold = 0.6): DriftChange[] {
  const removed: Array<[number, string, string, string]> = [];
  const added: Array<[number, string, string, string]> = [];
  for (let idx = 0; idx < changes.length; idx += 1) {
    const ch = changes[idx]!;
    if (ch.kind === "field_removed" && ch.expected !== null) {
      const parts = splitParentAndKey(ch.path);
      if (parts !== null) removed.push([idx, parts[0], parts[1], ch.expected]);
    } else if (ch.kind === "field_added" && ch.actual !== null) {
      const parts = splitParentAndKey(ch.path);
      if (parts !== null) added.push([idx, parts[0], parts[1], ch.actual]);
    }
  }
  if (removed.length === 0 || added.length === 0) return changes;

  const candidates: Array<[number, string, string, number, number]> = [];
  for (const [rIdx, rParent, rKey, rType] of removed) {
    for (const [aIdx, aParent, aKey, aType] of added) {
      if (rParent !== aParent || rType !== aType) continue;
      const score = renameSimilarity(rKey, aKey);
      if (score >= threshold) {
        candidates.push([score, changes[rIdx]!.path, changes[aIdx]!.path, rIdx, aIdx]);
      }
    }
  }
  if (candidates.length === 0) return changes;

  candidates.sort(
    (x, y) =>
      y[0] - x[0] || compareCodePoints(x[1], y[1]) || compareCodePoints(x[2], y[2]),
  );

  const usedRemoved = new Set<number>();
  const usedAdded = new Set<number>();
  const hints = new Map<number, string>();
  for (const [, rPath, aPath, rIdx, aIdx] of candidates) {
    if (usedRemoved.has(rIdx) || usedAdded.has(aIdx)) continue;
    usedRemoved.add(rIdx);
    usedAdded.add(aIdx);
    const hint = `possible rename: ${rPath} -> ${aPath}`;
    hints.set(rIdx, hint);
    hints.set(aIdx, hint);
  }
  if (hints.size === 0) return changes;

  return changes.map((ch, idx) => {
    const hint = hints.get(idx);
    return hint !== undefined ? { ...ch, hint } : ch;
  });
}

function validateSchemaNode(schema: unknown): SchemaNode {
  if (!isPlainObject(schema) || typeof schema.type !== "string") {
    throw new RangeError("schema must be a valid SchemaNode object with a string 'type'");
  }
  return schema as unknown as SchemaNode;
}

/** Compare a candidate payload against a pre-inferred SchemaNode. */
export function diffSchema(
  schema: SchemaNode,
  candidate: unknown,
  options: DiffOptions = {},
): DriftReport {
  const baseNode = validateSchemaNode(schema);
  const strictNumbers = resolveBoolOption(
    options.strictNumbers,
    options.strict_numbers,
    false,
    "strictNumbers",
  );
  const checkFormats = resolveBoolOption(
    options.checkFormats,
    options.check_formats,
    false,
    "checkFormats",
  );
  const ignoreEmptyArrays = resolveBoolOption(
    options.ignoreEmptyArrays,
    options.ignore_empty_arrays,
    true,
    "ignoreEmptyArrays",
  );
  const allowExtraFields = resolveBoolOption(
    options.allowExtraFields,
    options.allow_extra_fields,
    true,
    "allowExtraFields",
  );
  const detectRenames = resolveBoolOption(
    options.detectRenames,
    options.detect_renames,
    false,
    "detectRenames",
  );
  const ignorePaths = resolveArrayOption(
    options.ignorePaths,
    options.ignore_paths,
    "ignorePaths",
  );

  const candNode = inferNode(candidate, strictNumbers, checkFormats);
  const compiledIgnores = ignorePaths.map((p) => tokenizePath(p));
  const changes: DriftChange[] = [];

  diffNodes(
    baseNode,
    candNode,
    "$",
    compiledIgnores,
    checkFormats,
    ignoreEmptyArrays,
    allowExtraFields,
    changes,
  );

  changes.sort((a, b) => compareCodePoints(a.path, b.path) || compareCodePoints(a.kind, b.kind));

  const finalChanges = detectRenames ? annotateRenameHints(changes) : changes;

  let breaking = 0;
  let warning = 0;
  let nonBreaking = 0;
  for (const c of finalChanges) {
    if (c.severity === "breaking") breaking += 1;
    else if (c.severity === "warning") warning += 1;
    else nonBreaking += 1;
  }

  return {
    has_drift: finalChanges.length > 0,
    has_breaking: breaking > 0,
    summary: {
      total: finalChanges.length,
      breaking,
      warning,
      non_breaking: nonBreaking,
    },
    changes: finalChanges,
  };
}

/** Infer schema from baseline and detect drift in candidate. */
export function diff(
  baseline: unknown,
  candidate: unknown,
  options: DiffOptions = {},
): DriftReport {
  const schema = inferSchema(baseline, options);
  return diffSchema(schema, candidate, options);
}

function escapeMd(text: string): string {
  return text.replace(/\|/g, "\\|");
}

/** Format a DriftReport as 'text', 'markdown', or 'json'. */
export function formatReport(report: DriftReport, format: ReportFormat = "text"): string {
  if (format === "json") {
    return JSON.stringify(report, null, 2);
  }
  if (format === "text") {
    if (report.changes.length === 0) {
      return "No schema drift detected.";
    }
    const s = report.summary;
    const lines = [
      `Schema drift detected: ${s.total} change(s) (${s.breaking} breaking, ${s.warning} warning, ${s.non_breaking} non-breaking)`,
    ];
    for (const change of report.changes) {
      const hintSuffix = change.hint !== undefined ? ` (hint: ${change.hint})` : "";
      lines.push(
        `  [${change.severity.toUpperCase()}] ${change.kind}: ${change.message}${hintSuffix}`,
      );
    }
    return lines.join("\n");
  }
  if (format === "markdown") {
    if (report.changes.length === 0) {
      return "### JSON Drift Report\n\nNo schema drift detected.";
    }
    const s = report.summary;
    const lines = [
      "### JSON Drift Report",
      "",
      `- **Total:** ${s.total} (**Breaking:** ${s.breaking}, **Warning:** ${s.warning}, **Non-breaking:** ${s.non_breaking})`,
      "",
      "| Severity | Kind | Path | Message |",
      "| --- | --- | --- | --- |",
    ];
    for (const change of report.changes) {
      const msg =
        change.hint !== undefined
          ? `${change.message} *(hint: ${change.hint})*`
          : change.message;
      lines.push(
        `| \`${change.severity}\` | \`${change.kind}\` | \`${escapeMd(change.path)}\` | ${escapeMd(msg)} |`,
      );
    }
    return lines.join("\n");
  }
  throw new RangeError(`Unsupported report format: ${String(format)}`);
}
