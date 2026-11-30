// D-042 game executable choice: which exe Play starts and how the Settings control maps to settings.json.
// Runs under plain Node (type stripping): `npm test` in engine-ts.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  DEFAULT_GAME_EXE,
  GAME_EXE_CHOICES,
  effectiveGameExe,
  gameExeBits,
  gameExeChoice,
  isGameExe,
  withGameExeChoice,
} from "../src/facade/game-exe-logic.ts";
import { changedKeys, toFull } from "../src/facade/settings-map.ts";

test("override beats the release, the release beats the default", () => {
  assert.equal(DEFAULT_GAME_EXE, "Ascension.exe");
  assert.equal(effectiveGameExe(undefined, undefined), "Ascension.exe");
  assert.equal(effectiveGameExe(null, "Atherion.exe"), "Atherion.exe");
  assert.equal(effectiveGameExe("Ascension.exe", "Atherion.exe"), "Ascension.exe");
  assert.equal(effectiveGameExe("Atherion.exe", "Ascension.exe"), "Atherion.exe");
  assert.equal(effectiveGameExe("Atherion.exe", undefined), "Atherion.exe");
  // anything else is ignored (never start an unknown exe)
  assert.equal(effectiveGameExe("cmd.exe", "evil.exe"), "Ascension.exe");
  assert.equal(effectiveGameExe("atherion.exe", null), "Ascension.exe");
  assert.ok(isGameExe("Atherion.exe") && !isGameExe("Wow.exe") && !isGameExe(64));
});

test("control value from a profile entry", () => {
  assert.deepEqual([...GAME_EXE_CHOICES], ["release", "Ascension.exe", "Atherion.exe"]);
  assert.equal(gameExeChoice(undefined), "release");
  assert.equal(gameExeChoice({}), "release");
  assert.equal(gameExeChoice({ gameExe: null }), "release");
  assert.equal(gameExeChoice({ gameExe: "Atherion.exe" }), "Atherion.exe");
  assert.equal(gameExeChoice({ gameExe: "Ascension.exe" }), "Ascension.exe");
});

test("applying a choice keeps the rest of the profile and drops the key for 'follow release'", () => {
  const p = { path: "E:\\Games\\Atherion\\Standard", components: ["addon.questie"] };
  const ath = withGameExeChoice(p, "Atherion.exe");
  assert.deepEqual(ath, { ...p, gameExe: "Atherion.exe" });
  assert.equal("gameExe" in p, false, "input not mutated");
  const back = withGameExeChoice(ath, "release");
  assert.deepEqual(back, p);
  assert.equal("gameExe" in back, false, "no key written when following the release");
  assert.deepEqual(withGameExeChoice({ ...p, gameExe: null }, "release"), p);
  assert.equal(gameExeBits("Atherion.exe"), 64);
  assert.equal(gameExeBits("Ascension.exe"), 32);
});

test("settings round trip keeps the override and a change marks profiles for saving", () => {
  const raw = {
    profiles: { pristine: { path: "E:\\G\\S", components: [], gameExe: "Atherion.exe" } },
    extraLaunchArgs: [],
    launchWindowMode: "default",
    launchResolution: "",
    updateWindow: { enabled: false, startHour: 2, endHour: 6 },
  };
  const full = toFull(raw as never);
  assert.equal(full.profiles.pristine?.gameExe, "Atherion.exe");
  const next = { ...full, profiles: { pristine: withGameExeChoice(full.profiles.pristine!, "release") } };
  const patch = changedKeys(raw as never, next);
  assert.deepEqual(Object.keys(patch), ["profiles"]);
  assert.deepEqual(patch.profiles, { pristine: { path: raw.profiles.pristine.path, components: [] } });
});
