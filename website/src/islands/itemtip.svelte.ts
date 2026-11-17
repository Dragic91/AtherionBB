// Item tooltip state + action (tiny; the tooltip itself, ItemTip.svelte, loads on first hover).
export const tipState = $state<{ id: number; x: number; y: number; w: number; open: boolean; used: boolean }>({ id: 0, x: 0, y: 0, w: 0, open: false, used: false });
let hideTimer: ReturnType<typeof setTimeout> | undefined;

export function itemTip(el: HTMLElement, id: number | null | undefined) {
  let current = id ?? 0;
  const on = () => {
    if (!current) return;
    clearTimeout(hideTimer);
    const r = el.getBoundingClientRect();
    Object.assign(tipState, { id: current, x: r.right, y: r.top, w: r.width, open: true, used: true });
  };
  const off = () => { clearTimeout(hideTimer); hideTimer = setTimeout(() => (tipState.open = false), 60); };
  const ev = [['mouseenter', on], ['focus', on], ['mouseleave', off], ['blur', off]] as const;
  for (const [e, f] of ev) el.addEventListener(e, f);
  return {
    update(next: number | null | undefined) { current = next ?? 0; },
    destroy() { for (const [e, f] of ev) el.removeEventListener(e, f); },
  };
}
