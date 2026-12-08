import assert from "node:assert/strict";
import test from "node:test";

import { investigationBody, readApi } from "../app/request.mjs";

test("encodes explicit scope and converts dates to UTC", () => {
  assert.deepEqual(investigationBody(["target-1"], " Investigate ", "2026-01-01T10:00+02:00", "2026-01-01T11:00+02:00"), {
    target_ids: ["target-1"], question: "Investigate",
    start_time: "2026-01-01T08:00:00.000Z", end_time: "2026-01-01T09:00:00.000Z",
  });
  assert.throws(() => investigationBody([], "", "not a date", "not a date"));
});

test("sends bearer authorization and does not cache reports", async () => {
  const data = await readApi("/investigations", "demo-token", { method: "POST", body: "{}" }, async (path, request) => {
    assert.equal(path, "/api/investigations");
    assert.equal(request.headers.get("Authorization"), "Bearer demo-token");
    assert.equal(request.headers.get("Content-Type"), "application/json");
    assert.equal(request.cache, "no-store");
    return Response.json({ id: "report-1" }, { status: 201 });
  });
  assert.deepEqual(data, { id: "report-1" });
});

test("reports a denied scope from the backend", async () => {
  await assert.rejects(() => readApi("/investigations", "demo-token", {}, async () =>
    Response.json({ detail: "Investigation is not authorized." }, { status: 403 })),
  /not authorized/);
});
