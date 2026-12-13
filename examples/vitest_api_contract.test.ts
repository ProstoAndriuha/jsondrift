/**
 * Express recipe for guarding an HTTP response against contract drift.
 */

import express from "express";
import request from "supertest";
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

it.each([false, true])("checks /users response contract (breaking=%s)", async (breaking) => {
  const baselineSamples = [
    { id: 1, email: "alice@example.com", bio: null, timestamp: "2026-01-01T00:00:00Z" },
    { id: 2, email: "bob@example.com", bio: "Engineer", timestamp: "2026-01-02T00:00:00Z" },
  ];
  const app = express();
  app.get("/users/999", (_req, res) => {
    res.json({
      id: 999,
      bio: "Designer",
      timestamp: "2026-12-06T09:00:00Z",
      ...(breaking ? {} : { email: "carol@example.com" }),
    });
  });

  const response = await request(app).get("/users/999").expect(200);
  if (breaking) {
    expect(() => assertNoContractDrift(baselineSamples, response.body)).toThrow(/\$\.email/);
  } else {
    assertNoContractDrift(baselineSamples, response.body);
  }
});
