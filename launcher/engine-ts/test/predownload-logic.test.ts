// Pre-download view (LAUNCHER.md §3.13): check result + shell snapshot → the game page's state.
// Runs under plain Node (type stripping): `npm test` in engine-ts.
import { test } from "node:test";
import assert from "node:assert/strict";
import { derivePredownload, goLiveCountdown, predownloadPct } from "../src/facade/predownload-logic.ts";
import { changedKeys, toFull } from "../src/facade/settings-map.ts";

const MB = 1 << 20;
const sched = (over: Record<string, unknown> = {}) =>
  ({
    version: "0.7.0",
    goLive: "2026-11-20T18:00:00Z",
    notes: "Pre-patch",
    sequence: 12,
    bytesTotal: 480 * MB,
    bytesPresent: 0,
    complete: false,
    running: false,
    stopped: null,
    minimumLauncherVersion: null,
    ...over,
  }) as never;
const prog = (done: number, total: number) =>
  ({ phase: "downloading", bytesDone: done, bytesTotal: total, filesDone: 1, filesTotal: 3, rateBps: 4 * MB, etaSec: 90, current: [] }) as never;
const running = (p: unknown = null) => ({ op: { kind: "predownload", profile: "pristine", startedMs: 1, phase: "downloading" }, progress: p, stopped: null }) as never;

test("nothing scheduled → no pre-download", () => {
  assert.equal(derivePredownload(null, null, null, "pristine"), null);
  assert.equal(derivePredownload(undefined, undefined, null, "pristine"), null);
  assert.equal(derivePredownload(sched({ goLive: "soon" }), null, null, "pristine"), null);
});

test("available, then downloading with live bytes, then ready", () => {
  const a = derivePredownload(sched(), { op: null, progress: null, stopped: null } as never, null, "pristine")!;
  assert.equal(a.phase, "available");
  assert.equal(a.goLiveAt, Date.parse("2026-11-20T18:00:00Z"));
  assert.equal(a.bytesTotal, 480 * MB);
  assert.equal(a.bytesDone, 0);

  // resumed with 80 MB already on disk: the download's total is the missing 400 MB
  const d = derivePredownload(sched({ bytesPresent: 80 * MB }), running(), prog(100 * MB, 400 * MB), "pristine")!;
  assert.equal(d.phase, "downloading");
  assert.equal(d.bytesDone, 180 * MB);
  assert.equal(predownloadPct(d), 37);
  assert.equal(d.rateBps, 4 * MB);

  const r = derivePredownload(sched({ complete: true, bytesPresent: 480 * MB }), null, null, "pristine")!;
  assert.equal(r.phase, "ready");
  assert.equal(predownloadPct(r), 100);
});

test("paused by the player, by an update, or failed", () => {
  const stop = (reason: string, message = "") => ({ op: null, progress: null, stopped: { profile: "pristine", reason, message } }) as never;
  assert.equal(derivePredownload(sched({ bytesPresent: MB }), stop("paused"), null, "pristine")!.phase, "paused");
  assert.equal(derivePredownload(sched(), stop("update"), null, "pristine")!.phase, "paused");
  const e = derivePredownload(sched(), stop("disk_space", "not enough disk space"), null, "pristine")!;
  assert.equal(e.phase, "error");
  assert.equal(e.message, "not enough disk space");
  // partial files from an earlier session: Resume
  assert.equal(derivePredownload(sched({ bytesPresent: 3 * MB }), null, null, "pristine")!.phase, "paused");
  // another profile's state does not leak
  assert.equal(derivePredownload(sched(), stop("disk_space"), null, "hd")!.phase, "available");
  const otherRunning = { op: { kind: "predownload", profile: "hd", startedMs: 1, phase: "downloading" }, progress: null, stopped: null } as never;
  assert.equal(derivePredownload(sched(), otherRunning, null, "pristine")!.phase, "available");
});

test("goLiveCountdown splits the time left and ends at go-live", () => {
  const g = Date.parse("2026-11-20T18:00:00Z");
  assert.deepEqual(goLiveCountdown(g, g - ((2 * 24 + 3) * 3600 + 4 * 60 + 5) * 1000), { done: false, days: 2, hours: 3, minutes: 4, seconds: 5 });
  assert.deepEqual(goLiveCountdown(g, g), { done: true, days: 0, hours: 0, minutes: 0, seconds: 0 });
  assert.equal(goLiveCountdown(g, g + 5000).done, true);
});

test("the automatic pre-download setting maps and saves like any other key", () => {
  const s = { channel: "test", activeProfile: "pristine", profiles: {}, extraLaunchArgs: [], updateWindow: { enabled: false, startHour: 2, endHour: 6 }, autoPredownload: true, backgroundDownloads: true } as never;
  const f = toFull(s);
  assert.equal(f.autoPredownload, true);
  assert.deepEqual(changedKeys(s, { ...f, autoPredownload: false }, f), { autoPredownload: false });
  assert.deepEqual(changedKeys(s, f, f), {});
});
