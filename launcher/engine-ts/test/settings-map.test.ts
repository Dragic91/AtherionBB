// P16.6 channel bug (PTR -> Live switch): a save must never write back a value the caller did not change.
// Runs under plain Node (type stripping): `npm test` in engine-ts (ci.ps1 step).
import { test } from "node:test";
import assert from "node:assert/strict";
import { ARGS_ALLOWED, changedKeys, noticeWanted, toFull, toRaw, wtfBackupProfile } from "../src/facade/settings-map.ts";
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

// QoL (audit L8): schedule updates overnight, "limit while playing", window mode / resolution, launch arguments
test("QoL settings map to the shell keys (schedule, limit while playing, window mode, args)", () => {
  const ui = toFull(stored());
  assert.deepEqual(ui.updateSchedule, { enabled: false, from: "02:00", to: "06:00" });
  const raw = toRaw({
    ...ui,
    updateSchedule: { enabled: true, from: "23:00", to: "06:30" },
    limitWhilePlayingKbps: 512,
    windowMode: "borderless",
    resolution: "2560x1440",
    returnToLauncherOnExit: false,
    extraLaunchArgs: ["-windowed", "-evil", "-console"] as never,
  });
  assert.deepEqual(raw.updateWindow, { enabled: true, startHour: 23, endHour: 6 }, "overnight window wraps midnight");
  assert.equal(raw.bandwidthLimitWhilePlayingKbps, 512);
  assert.equal(raw.launchWindowMode, "windowed-fullscreen");
  assert.equal(raw.launchResolution, "2560x1440");
  assert.equal(raw.returnOnGameExit, false);
  assert.deepEqual(raw.extraLaunchArgs, ["-windowed", "-console"], "only allow-listed arguments are sent");
  // malformed hours fall back to the defaults instead of sending garbage
  const bad = toRaw({ ...ui, updateSchedule: { enabled: true, from: "25:00", to: "x" } });
  assert.deepEqual(bad.updateWindow, { enabled: true, startHour: 2, endHour: 6 });
  // stubs never reach the shell
  for (const k of ["syncWtfBetweenPcs", "autoUpdateAddons", "feedAutoDetect", "limitWhilePlayingKbps", "updateSchedule"]) {
    assert.ok(!(k in raw), k);
  }
  // round trip of every mapped mode
  for (const m of ["default", "windowed", "fullscreen", "borderless"] as const) {
    assert.equal(toFull({ ...stored(), ...toRaw({ ...ui, windowMode: m }) } as never).windowMode, m);
  }
});

test("notifyOnRelease off drops release notices only", () => {
  assert.equal(noticeWanted("update-available", false), false);
  assert.equal(noticeWanted("update-scheduled", false), false);
  assert.equal(noticeWanted("crash", false), true);
  assert.equal(noticeWanted("play-failed", false), true);
  assert.equal(noticeWanted("update-available", true), true);
});

test("a WTF backup restores into the profile it was taken from", () => {
  assert.equal(wtfBackupProfile("WTF-hd-20261116T101500Z.zip"), "hd");
  assert.equal(wtfBackupProfile("WTF-pristine-20261116T101500Z.zip"), "pristine");
  assert.equal(wtfBackupProfile("WTF-other-20261116T101500Z.zip"), null);
  assert.equal(wtfBackupProfile("../WTF-hd-20261116T101500Z.zip"), null);
});

test("the Linux Wine keys pass through unchanged and are sent only when edited", () => {
  const s = stored({ wineRunner: "auto", wineCommand: "", winePrefix: "", wineDxvkHudOff: true });
  const f = toFull(s);
  const raw = toRaw(f) as Record<string, unknown>;
  assert.equal(raw.wineRunner, "auto");
  assert.equal(raw.wineDxvkHudOff, true);
  assert.deepEqual(changedKeys(s, { ...f, wineRunner: "custom", wineCommand: "gamemoderun wine" }, f), {
    wineRunner: "custom",
    wineCommand: "gamemoderun wine",
  });
  assert.deepEqual(changedKeys(s, f, f), {});
});
