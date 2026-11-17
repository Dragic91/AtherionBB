<script module lang="ts">
  // WoW-style item tooltip for the armory and database (world database: bb-api GET /v1/db/items/{id}).
  // Usage: <ItemTip /> once per island, and `use:itemTip={itemId}` on each item name.
  import { request } from './api.ts';
  import { tipState } from './itemtip.svelte.ts';

  interface Item {
    id: number; name: string; description: string | null; quality: number; itemLevel: number; requiredLevel: number;
    class: number; subclass: number; inventoryType: number; bonding: number; armor: number;
    damage: { min: number; max: number; type: number; delayMs: number };
    stats: { type: number; value: number }[]; spells: { id: number; name: string; trigger: number }[];
    maxDurability?: number; sellPrice?: number;
  }

  const cache = new Map<number, Promise<Item | null>>();
  function load(id: number): Promise<Item | null> {
    let p = cache.get(id);
    if (!p) {
      p = request<Item>('GET', `/db/items/${id}`).catch(() => { cache.delete(id); return null; });
      cache.set(id, p);
    }
    return p;
  }
  const BOND: Record<number, string> = { 1: 'Binds when picked up', 2: 'Binds when equipped', 3: 'Binds when used', 4: 'Quest Item' };
  const SLOT: Record<number, string> = { 1: 'Head', 2: 'Neck', 3: 'Shoulder', 4: 'Shirt', 5: 'Chest', 6: 'Waist', 7: 'Legs', 8: 'Feet', 9: 'Wrist', 10: 'Hands', 11: 'Finger', 12: 'Trinket', 13: 'One-Hand', 14: 'Off Hand', 15: 'Ranged', 16: 'Back', 17: 'Two-Hand', 18: 'Bag', 19: 'Tabard', 20: 'Chest', 21: 'Main Hand', 22: 'Off Hand', 23: 'Held In Off-hand', 25: 'Thrown', 26: 'Ranged', 28: 'Relic' };
  const ARMOR: Record<number, string> = { 1: 'Cloth', 2: 'Leather', 3: 'Mail', 4: 'Plate', 6: 'Shield' };
  const WEAPON: Record<number, string> = { 0: 'Axe', 1: 'Axe', 2: 'Bow', 3: 'Gun', 4: 'Mace', 5: 'Mace', 6: 'Polearm', 7: 'Sword', 8: 'Sword', 10: 'Staff', 13: 'Fist Weapon', 15: 'Dagger', 16: 'Thrown', 18: 'Crossbow', 19: 'Wand', 20: 'Fishing Pole' };
  const PRIMARY: Record<number, string> = { 3: 'Agility', 4: 'Strength', 5: 'Intellect', 6: 'Spirit', 7: 'Stamina' };
  const RATING: Record<number, string> = { 12: 'defense rating', 13: 'dodge rating', 14: 'parry rating', 15: 'shield block rating', 31: 'hit rating', 32: 'critical strike rating', 35: 'resilience rating', 36: 'haste rating', 37: 'expertise rating', 38: 'attack power', 39: 'ranged attack power', 43: 'mana every 5 sec', 44: 'armor penetration rating', 45: 'spell power', 46: 'health every 5 sec', 47: 'spell penetration', 48: 'the block value of your shield' };
  const TRIGGER: Record<number, string> = { 0: 'Use:', 1: 'Equip:', 2: 'Chance on hit:', 5: 'Use:', 6: 'Learn:' };
  const equip = (t: number, v: number) => (t === 43 || t === 46 ? `Equip: Restores ${v} ${RATING[t]}.` : `Equip: Increases ${RATING[t] ?? `stat ${t}`} by ${v}.`);
</script>

<script lang="ts">
  let item = $state<Item | null>(null);
  let box: HTMLDivElement | undefined;
  let pos = $state({ left: 0, top: 0 });
  let loaded = 0;

  $effect(() => {
    const id = tipState.id;
    if (!tipState.open || !id || id === loaded) return;
    loaded = id;
    item = null;
    load(id).then((d) => { if (tipState.id === id) item = d; });
  });
  $effect(() => {
    void item;
    box = document.querySelector<HTMLDivElement>('.itip') ?? undefined;
    if (!tipState.open || !box) return;
    const w = box.offsetWidth, h = box.offsetHeight;
    let left = tipState.x + 12;
    if (left + w > innerWidth - 8) left = Math.max(8, tipState.x - tipState.w - w - 12);
    pos = { left, top: Math.min(Math.max(8, tipState.y), innerHeight - h - 8) };
  });
  const kind = $derived(item ? (item.class === 4 ? ARMOR[item.subclass] : item.class === 2 ? WEAPON[item.subclass] : '') ?? '' : '');
</script>

{#if tipState.open && tipState.id}
  <div class="itip" style="left: {pos.left}px; top: {pos.top}px" role="tooltip">
    {#if !item}<div class="itip__dim">Loading…</div>{:else}
      <div class="itip__name q-{item.quality}">{item.name}</div>
      {#if item.itemLevel}<div class="itip__gold">Item Level {item.itemLevel}</div>{/if}
      {#if BOND[item.bonding]}<div>{BOND[item.bonding]}</div>{/if}
      {#if SLOT[item.inventoryType] || kind}<div class="itip__row"><span>{SLOT[item.inventoryType] ?? ''}</span><span>{kind}</span></div>{/if}
      {#if item.damage.max > 0}<div class="itip__row"><span>{Math.round(item.damage.min)} - {Math.round(item.damage.max)} Damage</span><span>Speed {(item.damage.delayMs / 1000).toFixed(2)}</span></div>{/if}
      {#if item.armor}<div>{item.armor} Armor</div>{/if}
      {#each item.stats.filter((s) => PRIMARY[s.type]) as s}<div>+{s.value} {PRIMARY[s.type]}</div>{/each}
      {#if item.requiredLevel > 1}<div>Requires Level {item.requiredLevel}</div>{/if}
      {#each item.stats.filter((s) => !PRIMARY[s.type]) as s}<div class="itip__green">{equip(s.type, s.value)}</div>{/each}
      {#each item.spells as sp}<div class="itip__green">{TRIGGER[sp.trigger] ?? 'Equip:'} {sp.name}</div>{/each}
      {#if item.description}<div class="itip__gold">"{item.description}"</div>{/if}
    {/if}
  </div>
{/if}

<style>
  .itip { position: fixed; z-index: 60; width: 300px; padding: 10px 12px; border-radius: 6px; background: rgba(8, 12, 24, 0.96); border: 1px solid rgba(220, 220, 255, 0.28); box-shadow: 0 8px 28px rgba(0, 0, 0, 0.55); color: #fff; font-size: 0.82rem; line-height: 1.4; pointer-events: none; text-align: left; }
  .itip__name { font-size: 0.98rem; font-weight: 600; }
  .itip__gold { color: #ffd100; }
  .itip__green { color: #1eff00; }
  .itip__dim { color: #9aa0ad; }
  .itip__row { display: flex; justify-content: space-between; gap: 12px; }
</style>
