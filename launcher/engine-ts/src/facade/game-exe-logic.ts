// Game executable choice per profile (D-042): Ascension.exe (32-bit, default) or the native 64-bit Atherion.exe.
// Order = bb_client::process::resolve_game_exe: the profile override (settings.json `profiles.<id>.gameExe`), else
// the installed release's `gameExe` (state.json), else Ascension.exe. Pure; unit-tested in engine-ts/test/.
import type { GameExe } from "../types";

export type { GameExe };
export const GAME_EXES: readonly GameExe[] = ["Ascension.exe", "Atherion.exe"];
export const DEFAULT_GAME_EXE: GameExe = "Ascension.exe";

/** The Settings control's value: follow the release, or force one executable. */
export type GameExeChoice = "release" | GameExe;
export const GAME_EXE_CHOICES: readonly GameExeChoice[] = ["release", "Ascension.exe", "Atherion.exe"];

export const isGameExe = (v: unknown): v is GameExe => v === "Ascension.exe" || v === "Atherion.exe";

/** What Play starts: override > the installed release's exe > Ascension.exe. Unknown values count as absent. */
export function effectiveGameExe(override: unknown, release: unknown): GameExe {
  if (isGameExe(override)) return override;
  if (isGameExe(release)) return release;
  return DEFAULT_GAME_EXE;
}

/** The control value for a profile's settings entry. */
export function gameExeChoice(cfg: { gameExe?: GameExe | null } | undefined | null): GameExeChoice {
  return isGameExe(cfg?.gameExe) ? cfg!.gameExe! : "release";
}

/** A copy of the profile entry with the choice applied. "release" removes the key, so settings.json only carries an
 *  override when one is set (older launchers keep reading the file). */
export function withGameExeChoice<T extends { gameExe?: GameExe | null }>(cfg: T, choice: GameExeChoice): T {
  const { gameExe: _drop, ...rest } = cfg;
  return (choice === "release" ? rest : { ...rest, gameExe: choice }) as T;
}

/** 32-bit / 64-bit label suffix for an executable. */
export const gameExeBits = (exe: GameExe): 32 | 64 => (exe === "Atherion.exe" ? 64 : 32);
