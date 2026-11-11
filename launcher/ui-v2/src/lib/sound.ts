// UI sounds (Kenney Interface Sounds, CC0). Silent unless settings.sound is on.
const files = { click: "click_002", toggle: "toggle_002", confirm: "confirmation_002", error: "error_004", open: "open_002" } as const;
export type Sfx = keyof typeof files;
let enabled = true;
const cache = new Map<Sfx, HTMLAudioElement>();
export function setSoundEnabled(v: boolean) {
  enabled = v;
}
export function sfx(name: Sfx, volume = 0.35) {
  if (!enabled || typeof Audio === "undefined") return;
  let a = cache.get(name);
  if (!a) {
    a = new Audio(`/sfx/${files[name]}.ogg`);
    cache.set(name, a);
  }
  try {
    const n = a.cloneNode(true) as HTMLAudioElement;
    n.volume = volume;
    void n.play().catch(() => {});
  } catch {
    /* audio is optional */
  }
}
