# jsondrift (TypeScript / JavaScript)

Zero-dependency JSON schema inference and API contract drift detector for Node.js (`>= 18`) and TypeScript.

## Installation

```bash
npm install jsondrift
```

## Quick Start

```ts
import { diff, formatReport, inferSchemaFromSamples } from "jsondrift";

const baseline = { id: 1, user: { name: "Alice", email: "a@example.com" } };
const candidate = { id: "1", user: { name: "Bob" }, role: "admin" };

const report = diff(baseline, candidate);
console.log(report.has_breaking); // true
console.log(formatReport(report, "text"));
```

### Multi-sample baseline inference

```ts
const schema = inferSchemaFromSamples([
  { id: 1, bio: null, tags: [] },
  { id: 2, bio: "dev", tags: ["typescript"] },
]);
```

### CLI

```bash
npx jsondrift diff baseline.json candidate.json --ignore "$.meta.timestamp" --fail-on breaking
npx jsondrift infer sample1.json sample2.json > schema.json
npx jsondrift check schema.json candidate.json --format markdown
```
