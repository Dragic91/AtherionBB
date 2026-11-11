// Play-button state machine (LAUNCHER.md §2.6), driven by a simulated update until the engine
// is wired to the UI in P16.4.
import { fake } from "./fake";

export type PlayState = "UpdateAvailable" | "Updating" | "Paused" | "Ready" | "GameRunning";

class Play {
  state = $state<PlayState>("UpdateAvailable");
  progress = $state(0);
  phase = $state<string | null>(null);
  justReady = $state(false);
  started = $state(0);
  now = $state(Date.now());
  private timer: ReturnType<typeof setInterval> | null = null;

  get label(): string {
    switch (this.state) {
      case "UpdateAvailable":
        return `Update (${fake.release.sizeUpdate})`;
      case "Updating":
        return "Pause";
      case "Paused":
        return "Resume";
      case "Ready":
        return "Play";
      case "GameRunning":
        return "Running";
    }
  }

  get percent(): number {
    return this.state === "Ready" || this.state === "GameRunning" ? 100 : Math.round(this.progress * 100);
  }

  get status(): string {
    if (this.state === "Updating" || this.state === "Paused") {
      const ph = fake.progress.phases.find((p) => p.id === this.phase);
      const mb = Math.round((this.progress * fake.progress.totalBytes) / 1048576);
      return `${ph ? ph.label : "Starting"} · ${this.percent} % · ${mb} / 184 MB`;
    }
    if (this.state === "GameRunning") return `Game running · ${Math.round((this.now - this.started) / 1000)} s`;
    if (this.state === "Ready") return "Up to date";
    return "Update available";
  }

  private phaseAt(p: number): string {
    let acc = 0;
    for (const ph of fake.progress.phases) {
      acc += ph.share;
      if (p <= acc + 1e-9) return ph.id;
    }
    return fake.progress.phases[fake.progress.phases.length - 1].id;
  }

  private tick = () => {
    this.progress = Math.min(1, this.progress + 0.012);
    this.phase = this.phaseAt(this.progress);
    this.now = Date.now();
    if (this.progress >= 1) {
      this.stop();
      this.state = "Ready";
      this.justReady = true;
      setTimeout(() => (this.justReady = false), 900);
    }
  };

  private stop() {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
  }

  click() {
    if (this.state === "UpdateAvailable" || this.state === "Paused") {
      this.state = "Updating";
      if (!this.timer) this.timer = setInterval(this.tick, 80);
    } else if (this.state === "Updating") {
      this.state = "Paused";
      this.stop();
    } else if (this.state === "Ready") {
      this.state = "GameRunning";
      this.started = Date.now();
      const t = setInterval(() => (this.now = Date.now()), 500);
      setTimeout(() => {
        clearInterval(t);
        this.state = "Ready";
      }, 4000);
    }
  }
}

export const play = new Play();
