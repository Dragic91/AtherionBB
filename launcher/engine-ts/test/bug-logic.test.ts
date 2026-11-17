// "Report a bug" form checks and /v1/bugs/mine mapping. Runs under plain Node (type stripping): `npm test` in engine-ts.
import { test } from "node:test";
import assert from "node:assert/strict";
import { BUG_CATEGORIES, BUG_STATUSES, bugFormErrors, normalizeBugReport } from "../src/facade/bug-logic.ts";

const ok = { category: "quest" as const, title: "Hogger does not respawn", body: "Waited twenty minutes at the camp.", characterGuid: null };

test("categories and statuses match bb-api", () => {
  assert.deepEqual([...BUG_CATEGORIES], ["gameplay", "quest", "item", "npc", "launcher", "website", "other"]);
  assert.deepEqual([...BUG_STATUSES], ["open", "confirmed", "fixed", "wontfix"]);
});

test("a valid form has no errors", () => {
  assert.deepEqual(bugFormErrors(ok), {});
  assert.deepEqual(bugFormErrors({ ...ok, title: "é".repeat(120), body: "ü".repeat(8000) }), {}, "code points, not bytes");
});

test("every field is checked", () => {
  const e = bugFormErrors({ category: "", title: "  ab  ", body: "short", characterGuid: null, zone: "z".repeat(65) });
  assert.deepEqual(Object.keys(e), ["category", "title", "body", "zone"]);
  assert.ok(bugFormErrors({ ...ok, title: "x".repeat(121) }).title);
  assert.ok(bugFormErrors({ ...ok, body: "y".repeat(8001) }).body);
});

test("mine rows are normalised", () => {
  const r = normalizeBugReport({
    id: 7,
    category: "npc",
    title: "T",
    body: "B",
    character: "Elyndra",
    zone: null,
    status: "fixed",
    staffNote: "Done",
    source: "web",
    diagnosticsAttached: true,
    createdAt: "2026-11-17T10:00:00Z",
    updatedAt: "2026-11-18T10:00:00Z",
  });
  assert.equal(r.id, 7);
  assert.equal(r.status, "fixed");
  assert.equal(r.source, "web");
  assert.equal(r.character, "Elyndra");
  const odd = normalizeBugReport({ id: "x", category: "exploit", status: "??", createdAt: "2026-11-17T10:00:00Z" });
  assert.deepEqual([odd.id, odd.category, odd.status, odd.source, odd.updatedAt], [0, "other", "open", "launcher", "2026-11-17T10:00:00Z"]);
});
