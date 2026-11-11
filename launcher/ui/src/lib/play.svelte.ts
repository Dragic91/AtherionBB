// Adapter: the existing dial / status bar read this object; the state now comes from the real
// engine (src/lib/engine, P16.4). The machine itself lives in engine/play.ts so ui-v2 can reuse it.
import { checkNow, playAction, playState, type PlayState } from "./engine";

class Play {
  current = $state<PlayState>({ id: "NoProfile", label: "Set up", fraction: 0, detail: "", profile: "pristine" });
  justReady = $state(false);
  /** Set by the page: opens the first-run wizard. */
  onSetup: () => void = () => {};

  constructor() {
    playState.subscribe((s) => {
      const wasReady = this.current.id === "Ready";
      this.current = s;
      if (s.id === "Ready" && !wasReady) {
        this.justReady = true;
        setTimeout(() => (this.justReady = false), 900);
      }
    });
  }

  get state(): string {
    return this.current.id;
  }
  get progress(): number {
    return this.current.fraction;
  }
  get phase(): string | null {
    return this.current.id === "Updating" ? this.current.detail.split(" ")[0] : null;
  }
  get label(): string {
    return this.current.label;
  }
  get percent(): number {
    return this.current.id === "Ready" || this.current.id === "GameRunning" ? 100 : Math.round(this.current.fraction * 100);
  }
  get status(): string {
    const c = this.current;
    switch (c.id) {
      case "NoProfile":
        return "No game folder set up yet";
      case "Ready":
        return c.detail ? `Up to date · ${c.detail}` : "Ready";
      case "GameRunning":
        return `Game running · ${c.detail}`;
      default:
        return c.detail || c.label;
    }
  }

  check() {
    void checkNow();
  }

  click() {
    if (this.current.id === "NoProfile") this.onSetup();
    else void playAction(this.current);
  }
}

export const play = new Play();
