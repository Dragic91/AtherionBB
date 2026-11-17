// atherion:// parser (mirror of src-tauri/src/deeplink.rs). Runs under plain Node: `npm test` in engine-ts.
import { test } from "node:test";
import assert from "node:assert/strict";
import { parseDeepLink as p } from "../src/facade/deeplink.ts";

test("accepts the four links", () => {
  assert.deepEqual(p("atherion://armory/Thorgrim"), { kind: "armory", name: "Thorgrim" });
  assert.deepEqual(p("atherion://armory/tHORGRIM/"), { kind: "armory", name: "Thorgrim" });
  assert.deepEqual(p("atherion://shop/mount-big-battle-bear"), { kind: "shop", sku: "mount-big-battle-bear" });
  assert.deepEqual(p("atherion://news/patch-1-2"), { kind: "news", id: "patch-1-2" });
  assert.deepEqual(p("atherion://play"), { kind: "play" });
  assert.deepEqual(p("atherion://play/"), { kind: "play" });
  assert.deepEqual(p("ATHERION://play"), { kind: "play" });
  assert.ok(p(`atherion://armory/${"A".repeat(12)}`));
  assert.ok(p(`atherion://shop/${"a".repeat(64)}`));
});

test("rejects bad names, slugs, targets and extras", () => {
  for (const n of ["", "T", "Thorgrimthorg", "Thor1", "Thor-grim", "Th%C3%B6r", "Thör", "Thor grim"]) assert.equal(p(`atherion://armory/${n}`), null, n);
  for (const s of ["", "Mount", "mount_bear", "mount.bear", "a/b", "..", "mount bear", "a".repeat(65)]) {
    assert.equal(p(`atherion://shop/${s}`), null, s);
    assert.equal(p(`atherion://news/${s}`), null, s);
  }
  for (const u of ["https://armory/Thorgrim", "bronzebeard://play", "atherion:play", "atherion://settings", "atherion://Armory/Thorgrim",
    "atherion://play?x=1", "atherion://play#x", "atherion://u:p@play", "atherion://play:80", "atherion://play/now", "atherion://armory/Thorgrim/gear",
    "not a url", `atherion://news/${"a".repeat(200)}`]) assert.equal(p(u), null, u);
});
