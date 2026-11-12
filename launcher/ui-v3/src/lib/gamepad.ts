// Controller navigation (P20.16, spec §13.5 #16): a gamepad drives the same keyboard paths the UI already has.
// D-pad / left stick = arrow keys on the focused element (the shop grid moves its focus; elsewhere up/down step through
// the focusable controls like Shift+Tab / Tab), A = activate (click), B = Escape (close / back), LB / RB = previous /
// next tab in the focused tab list, Start = open the shop cart. Standard mapping only (W3C "standard" layout); nothing
// runs until a pad is connected, and the poll stops when the window is hidden.
const FOCUSABLE = "button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea, a[href], [tabindex]:not([tabindex='-1'])";
const REPEAT_MS = 180;
const FIRST_REPEAT_MS = 380;

type Btn = "up" | "down" | "left" | "right" | "a" | "b" | "lb" | "rb" | "start";
const MAP: Record<number, Btn> = { 12: "up", 13: "down", 14: "left", 15: "right", 0: "a", 1: "b", 4: "lb", 5: "rb", 9: "start" };
const KEY: Partial<Record<Btn, string>> = { up: "ArrowUp", down: "ArrowDown", left: "ArrowLeft", right: "ArrowRight", b: "Escape" };

let started = false;

function key(k: string, target: Element | null) {
  const el = (target as HTMLElement | null) ?? document.body;
  const ev = new KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true });
  const handled = !el.dispatchEvent(ev);
  return handled;
}

/** Step focus like Tab / Shift+Tab (visible controls only). */
function step(dir: 1 | -1) {
  const all = [...document.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((e) => e.offsetParent !== null || e === document.activeElement);
  const dialog = document.querySelector<HTMLElement>("[role='dialog'][aria-modal='true']");
  const list = dialog ? all.filter((e) => dialog.contains(e)) : all;
  if (!list.length) return;
  const i = list.indexOf(document.activeElement as HTMLElement);
  const n = list[(i + dir + list.length) % list.length] ?? list[0];
  n.focus();
  n.scrollIntoView({ block: "nearest" });
}

function press(b: Btn) {
  const active = document.activeElement;
  switch (b) {
    case "a":
      if (active && active !== document.body) (active as HTMLElement).click();
      else step(1);
      return;
    case "start":
      window.dispatchEvent(new CustomEvent("bb-gamepad-start"));
      return;
    case "lb":
    case "rb": {
      // move within the nearest tab list / radio group (category tabs, segmented controls)
      const group = active?.closest("[role='tablist'], [role='radiogroup']");
      if (group) key(b === "lb" ? "ArrowLeft" : "ArrowRight", active);
      return;
    }
    default: {
      const handled = key(KEY[b]!, active);
      if (handled || b === "left" || b === "right") return;
      if (b === "up" || b === "down") step(b === "down" ? 1 : -1);
    }
  }
}

export function startGamepad() {
  if (started || typeof window === "undefined" || !("getGamepads" in navigator)) return;
  started = true;
  const held = new Map<Btn, number>();
  let raf = 0;
  const loop = (t: number) => {
    raf = 0;
    const pads = navigator.getGamepads().filter((p): p is Gamepad => !!p && p.mapping === "standard");
    if (!pads.length || document.visibilityState !== "visible") return;
    const now = new Set<Btn>();
    for (const p of pads) {
      for (const [i, b] of Object.entries(MAP)) if (p.buttons[Number(i)]?.pressed) now.add(b);
      const [x, y] = [p.axes[0] ?? 0, p.axes[1] ?? 0];
      if (y < -0.6) now.add("up");
      if (y > 0.6) now.add("down");
      if (x < -0.6) now.add("left");
      if (x > 0.6) now.add("right");
    }
    for (const b of now) {
      const since = held.get(b);
      if (since === undefined) {
        held.set(b, t);
        press(b);
      } else if (["up", "down", "left", "right"].includes(b) && t - since > FIRST_REPEAT_MS) {
        held.set(b, t - FIRST_REPEAT_MS + REPEAT_MS);
        press(b);
      }
    }
    for (const b of [...held.keys()]) if (!now.has(b)) held.delete(b);
    raf = requestAnimationFrame(loop);
  };
  const kick = () => {
    if (!raf) raf = requestAnimationFrame(loop);
  };
  window.addEventListener("gamepadconnected", kick);
  document.addEventListener("visibilitychange", kick);
  kick();
}
