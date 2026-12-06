/**
 * Drop-in Vitest helper for guarding API responses against contract drift.
 */

import { expect, it } from "vitest";
import { diffSchema, formatReport, inferSchemaFromSamples } from "jsondrift";

export function assertNoContractDrift(
  baselineSamples: readonly unknown[],
  candidatePayload: unknown,
  ignorePaths: readonly string[] = ["$..request_id", "$.timestamp"],
): void {
  const schema = inferSchemaFromSamples(baselineSamples, { checkFormats: true });
  const report = diffSchema(schema, candidatePayload, {
    ignorePaths,
    checkFormats: true,
  });
  expect(report.has_breaking, formatReport(report, "text")).toBe(false);
}

it("keeps /users response contract intact", () => {
  const baselineSamples = [
    { id: 1, email: "alice@example.com", bio: null, timestamp: "2026-01-01T00:00:00Z" },
    { id: 2, email: "bob@example.com", bio: "Engineer", timestamp: "2026-01-02T00:00:00Z" },
  ];
  const liveResponse = {
    id: 999,
    email: "carol@example.com",
    bio: "Designer",
    timestamp: "2026-12-06T09:00:00Z",
  };
  assertNoContractDrift(baselineSamples, liveResponse);
});
