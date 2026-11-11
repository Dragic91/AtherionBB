// The ONE place the UI binds to the launcher core.
//
// Today: the in-browser mock (realistic timers, every state reachable).
// To use the real Tauri bridge, replace the line below with the real module once it exists, e.g.
//   export * from "../../../ui/src/lib/engine";
// The real module must export the same names (see README.md "Engine interface").
export * from "./engine/mock";
export * from "./engine/types";
