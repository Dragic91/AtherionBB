// Unread markers (news / patch notes). Runs under plain Node (type stripping): `npm test` in engine-ts.
import { test } from "node:test";
import assert from "node:assert/strict";
import { isUnread, newlySeen, newsSeenId, patchSeenId, unreadNewsCount, UNREAD_DAYS } from "../src/facade/qol-logic.ts";

const now = Date.parse("2026-11-17T12:00:00Z");

test("ids are prefixed per kind", () => {
  assert.equal(newsSeenId("n-1"), "news:n-1");
  assert.equal(patchSeenId("1.2.0"), "pn:1.2.0");
});

test("unread = not seen and recent", () => {
  const seen = new Set(["news:a"]);
  assert.equal(isUnread("news:a", "2026-11-16", seen, now), false, "seen");
  assert.equal(isUnread("news:b", "2026-11-16", seen, now), true);
  assert.equal(isUnread("news:c", "2026-09-01", seen, now), false, `older than ${UNREAD_DAYS} days`);
  assert.equal(isUnread("news:d", "not a date", seen, now), false);
});

test("news count and newly seen ids", () => {
  const items = [
    { id: "a", date: "2026-11-15" },
    { id: "b", date: "2026-11-14" },
    { id: "c", date: "2026-01-01" },
  ];
  assert.equal(unreadNewsCount(items, new Set(), now), 2);
  assert.equal(unreadNewsCount(items, new Set(["news:a"]), now), 1);
  assert.deepEqual(newlySeen(["news:a", "news:b", "news:b", ""], new Set(["news:a"])), ["news:b"]);
});
