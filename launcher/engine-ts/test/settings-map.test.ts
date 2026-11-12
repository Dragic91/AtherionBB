// P16.6 channel bug (PTR -> Live switch): a save must never write back a value the caller did not change.
// Runs under plain Node (type stripping): `npm test` in engine-ts (ci.ps1 step).
import { test } from "node:test";
import assert from "node:assert/strict";
import { ARGS_ALLOWED, changedKeys, toFull } from "../src/facade/settings-map.ts";
import { EXTRA_ARGS_ALLOWED } from "../src/facade/types.ts";

// a stored settings.json as the shell returns it (only the keys the mapping touches matter here)
const stored = (over: Record<string, unknown> = {}) =>
  ({
    channel: "test",
    activeProfile: "pristine",
    profiles: { pristine: { path: "E:\G\standard", components: [] } },
    pinnedVersion: null,
    ascensionHdPatches: true,
    launchBehavior: "keep-open",
    launchBehaviorAsked: false,
    closeBehavior: "ask",
    extraLaunchArgs: [],
    startWithWindows: false,
    startMinimized: false,
    bandwidthLimitKbps: 0,
    bandwidthLimitWhilePlayingKbps: 0,
    backgroundDownloads: true,
    updateWindow: { enabled: false, startHour: 2, endHour: 6 },
    launchWindowMode: "default",
    launchResolution: "1920x1080",
    returnOnGameExit: true,
    fontScale: 1,
    ...over,
  }) as never;

test("the arg allow-list matches types.ts", () => {
  assert.deepEqual([...ARGS_ALLOWED], [...EXTRA_ARGS_ALLOWED]);
});

test("a stale full settings object does not switch the channel back (root cause of PTR -> Live)", () => {
  // the UI copy was taken while the channel was still Live; the shell has since moved to PTR (test)
  const uiCopy = toFull(stored({ channel: "stable" }));
  const now = stored({ channel: "test" });
  // old behaviour (no base): the stale channel is in the diff against the stored settings
  assert.equal(changedKeys(now, { ...uiCopy, launchBehaviorAsked: true })["channel"], "stable");
  // fixed: the caller's starting point is the base; only what it changed is sent
  const patch = changedKeys(now, { ...uiCopy, launchBehaviorAsked: true }, uiCopy);
  assert.deepEqual(Object.keys(patch), ["launchBehaviorAsked"]);
});

test("settingsPatch semantics: merge into the CURRENT stored settings sends only the patch", () => {
  const now = toFull(stored());
  const patch = changedKeys(stored(), { ...now, ascensionHdPatches: false }, now);
  assert.deepEqual(patch, { ascensionHdPatches: false });
});

test("a key changed in the editor is sent; one equal to the stored value is not", () => {
  const base = toFull(stored({ channel: "stable" }));
  const edited = { ...base, channel: "test" as const, resolution: "2560x1440" };
  const patch = changedKeys(stored({ channel: "test" }), edited, base);
  assert.deepEqual(patch, { launchResolution: "2560x1440" });
});

test("profiles created by the shell after the editor opened are kept", () => {
  const base = toFull(stored({ profiles: {} }));
  const now = stored(); // the wizard created the Standard profile meanwhile
  const patch = changedKeys(now, { ...base, sound: false } as never, base);
  assert.ok(!("profiles" in patch) && !("activeProfile" in patch), JSON.stringify(patch));
});
