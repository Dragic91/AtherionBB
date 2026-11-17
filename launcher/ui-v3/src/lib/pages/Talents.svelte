<script lang="ts">
  import { className } from "$lib/i18n/engine-text";
  import * as et from "$lib/i18n/engine-text";
  import { t, tn } from "$lib/i18n";
  // Talent Builder: plan a Warcraft Reborn build. The trees are read from the player's own client by the shell
  // (talent_data, D-032: nothing bundled or uploaded); the rules and the build code are engine-ts facade/talents.ts
  // (mirror of bb-model talentcalc.rs). Click adds a rank, right-click (or Shift+click, Delete) removes one.
  import { onDestroy } from "svelte";
  import * as engine from "$lib/engine";
  import type { TalentBlock, TalentCode, TalentData, TalentNode, TalentTree } from "$lib/engine";
  import { app } from "$lib/app.svelte";
  import Icon from "$lib/components/Icon.svelte";
  import Avatar from "$lib/components/Avatar.svelte";

  const CLASSES = engine.TALENT_CLASSES;
  const LEVELS = Array.from({ length: engine.TALENT_MAX_LEVEL - engine.TALENT_FIRST_LEVEL + 1 }, (_, i) => engine.TALENT_MAX_LEVEL - i);
  // cell geometry (px): keep in step with the CSS below
  const CELL = 40;
  const GAP_X = 18;
  const GAP_Y = 12;

  let classId = $state(1);
  let level = $state(60);
  let data = $state<TalentData | null>(null);
  let ranks = $state<number[][]>([]);
  let importText = $state("");
  let importError = $state<string | null>(null);
  let hover = $state<{ tab: number; idx: number } | null>(null);
  let brokenIcons = $state<Set<number>>(new Set());
  let timer: ReturnType<typeof setTimeout> | undefined;
  let seq = 0;

  const tree = $derived<TalentTree | null>(data?.tree && ranks.length === data.tree.tabs.length ? data.tree : null);
  const cls = $derived(CLASSES.find((c) => c.id === classId) ?? CLASSES[0]);
  const spent = $derived(tree ? engine.talentsSpent(tree, ranks) : 0);
  const budget = $derived(tree ? engine.talentBudget(tree, level) : 0);
  const code = $derived(tree ? engine.encodeTalents(tree.classId, level, ranks) : "");
  const invalid = $derived(tree ? engine.validateTalents(tree, ranks, level) : null);
  const needed = $derived(tree && invalid ? engine.levelNeeded(tree, ranks) : null);
  const rows = $derived(tree ? Math.max(0, ...tree.tabs.flatMap((t) => t.talents.map((x) => x.row))) + 1 : 11);
  const cols = $derived(tree ? Math.max(3, ...tree.tabs.flatMap((t) => t.talents.map((x) => x.col))) + 1 : 4);

  async function load(id: number, apply?: TalentCode) {
    const mine = ++seq;
    clearTimeout(timer);
    if (data?.tree && data.tree.classId !== id) data = { ...data, tree: null, state: "loading" };
    const d = await engine.talentData(id);
    if (mine !== seq) return;
    data = d;
    if (d.state === "loading" || d.state === "idle") {
      timer = setTimeout(() => void load(id, apply), 1500);
      return;
    }
    if (d.tree) {
      ranks = engine.emptyTalents(d.tree);
      if (apply) applyCode(apply, d.tree);
    }
  }

  function pickClass(id: number) {
    if (id === classId && data?.tree) return;
    classId = id;
    ranks = [];
    hover = null;
    void load(id);
  }

  function applyCode(c: TalentCode, tr: TalentTree, announce = false) {
    const fit = engine.fitTalents(c, tr);
    if (typeof fit === "string") {
      importError = et.talentCodeErrorText(fit);
      return;
    }
    const bad = engine.validateTalents(tr, fit, c.level);
    if (bad) {
      importError = t("tal.breaksRule", { rule: et.talentBlockText(tr, Math.max(0, bad.tab), bad.block) });
      return;
    }
    ranks = fit;
    level = c.level;
    importError = null;
    if (announce) app.toast("success", t("tal.loaded"));
  }

  function importCode(text: string, announce = false) {
    const c = engine.decodeTalents(text);
    if (typeof c === "string") {
      importError = et.talentCodeErrorText(c);
      return;
    }
    importError = null;
    if (c.classId !== classId || !data?.tree) {
      classId = c.classId;
      ranks = [];
      void load(c.classId, c);
    } else applyCode(c, data.tree, announce);
  }

  // `atherion://talents/<code>` (app.talentCode): load that build; otherwise the first class once
  let started = false;
  $effect(() => {
    const c = app.talentCode;
    if (c) {
      app.talentCode = null;
      started = true;
      importText = c;
      importCode(c);
    } else if (!started) {
      started = true;
      void load(classId);
    }
  });
  onDestroy(() => {
    seq++;
    clearTimeout(timer);
  });

  function add(tab: number, idx: number) {
    if (!tree || engine.canAddTalent(tree, ranks, level, tab, idx)) return;
    ranks[tab][idx]++;
  }
  function remove(tab: number, idx: number) {
    if (!tree || !engine.canRemoveTalent(tree, ranks, level, tab, idx)) return;
    ranks[tab][idx]--;
  }
  function reset() {
    if (tree) ranks = engine.emptyTalents(tree);
  }

  type NodeState = "maxed" | "partial" | "open" | "locked";
  function gated(b: TalentBlock | null): boolean {
    return !!b && (b.kind === "level" || b.kind === "tab-points" || b.kind === "requires");
  }
  function nodeState(tr: TalentTree, tab: number, idx: number): NodeState {
    const n = tr.tabs[tab].talents[idx];
    const r = ranks[tab][idx];
    if (r >= n.ranks.length) return "maxed";
    if (r > 0) return "partial";
    return gated(engine.canAddTalent(tr, ranks, level, tab, idx)) ? "locked" : "open";
  }
  /** Every unmet gate of a talent (the tooltip lists them all). */
  function unmet(tr: TalentTree, tab: number, n: TalentNode): string[] {
    const out: string[] = [];
    if (level < n.level) out.push(et.talentBlockText(tr, tab, { kind: "level", level: n.level }));
    if (n.points > 0 && engine.tabPoints(tr, ranks, tab, n.points) < n.points) out.push(et.talentBlockText(tr, tab, { kind: "tab-points", points: n.points }));
    for (const r of n.requires) if (engine.rankOf(tr, ranks, r.id) < r.rank) out.push(et.talentBlockText(tr, tab, { kind: "requires", ...r }));
    return out;
  }

  function iconUrl(id: number): string | null {
    return data?.baseUrl && id && !brokenIcons.has(id) ? `${data.baseUrl}spellicon/${id}.png` : null;
  }
  function iconFailed(id: number) {
    brokenIcons = new Set([...brokenIcons, id]);
  }

  const cx = (col: number) => col * (CELL + GAP_X) + CELL / 2;
  const cy = (row: number) => row * (CELL + GAP_Y) + CELL / 2;
  /** Prerequisite arrows of one tab: from the required talent to the one that needs it. */
  function arrows(tr: TalentTree, tab: number) {
    const list = tr.tabs[tab].talents;
    const out: { d: string; head: string; met: boolean }[] = [];
    for (const n of list) {
      for (const req of n.requires) {
        const from = list.find((x) => x.id === req.id);
        if (!from) continue;
        const met = engine.rankOf(tr, ranks, req.id) >= req.rank;
        const h = CELL / 2;
        let d: string;
        let head: string;
        if (from.col === n.col) {
          const [x, y1, y2] = [cx(n.col), cy(from.row) + h, cy(n.row) - h - 1];
          d = `M${x},${y1} L${x},${y2 - 5}`;
          head = `M${x - 5},${y2 - 6} L${x + 5},${y2 - 6} L${x},${y2} Z`;
        } else if (from.row === n.row) {
          const dir = n.col > from.col ? 1 : -1;
          const [y, x1, x2] = [cy(n.row), cx(from.col) + dir * h, cx(n.col) - dir * (h + 1)];
          d = `M${x1},${y} L${x2 - dir * 5},${y}`;
          head = `M${x2 - dir * 6},${y - 5} L${x2 - dir * 6},${y + 5} L${x2},${y} Z`;
        } else {
          const dir = n.col > from.col ? 1 : -1;
          const [x1, y1, x2, y2] = [cx(from.col) + dir * h, cy(from.row), cx(n.col), cy(n.row) - h - 1];
          d = `M${x1},${y1} L${x2},${y1} L${x2},${y2 - 5}`;
          head = `M${x2 - 5},${y2 - 6} L${x2 + 5},${y2 - 6} L${x2},${y2} Z`;
        }
        out.push({ d, head, met });
      }
    }
    return out;
  }

  async function copy(text: string, what: string) {
    try {
      await navigator.clipboard.writeText(text);
      app.toast("success", t("tal.copied", { what }));
    } catch {
      app.toast("error", t("tal.copyFailed"));
    }
  }

  function keydown(e: KeyboardEvent, tab: number, idx: number) {
    if (e.key === "Delete" || e.key === "Backspace" || e.key === "-") {
      e.preventDefault();
      remove(tab, idx);
    } else if (e.key === "+") {
      e.preventDefault();
      add(tab, idx);
    }
  }
</script>

<div class="page">
  <header class="page-head">
    <div>
      <div class="eyebrow">{t("db.eyebrow")}</div>
      <h1 class="h-display">{t("page.talents")}</h1>
      <p>{t("tal.intro")}</p>
    </div>
  </header>

  <div class="toolbar" role="group" aria-label={t("stats.col.class")}>
    {#each CLASSES as c}
      <button class="chip cls-chip cls-{c.token}" aria-pressed={classId === c.id} onclick={() => pickClass(c.id)}><Avatar cls={c.token} size={16} />{className(c.token) || c.name}</button>
    {/each}
  </div>

  {#if tree}
    <section class="panel summary" aria-live="polite">
      <div class="stat">
        <span class="caps dim">{t("orders.points")}</span>
        <span class="big num" data-testid="talent-points"><strong>{budget - spent}</strong> {t("tal.left")}</span>
        <span class="dim num">{t("tal.spent", { spent, budget })} · {engine.talentSplit(tree, ranks)}</span>
      </div>
      <label class="stat lvl">
        <span class="caps dim">{t("db.levelCol")}</span>
        <select class="input" bind:value={level} aria-label={t("tal.charLevel")}>
          {#each LEVELS as l}<option value={l}>{l}</option>{/each}
        </select>
      </label>
      <div class="grow">
        {#if invalid}
          <div class="warn" role="alert"><Icon name="alert" size={15} />
            {needed ? t("tal.needsLevel", { n: needed }) : t("tal.noFit")}
            {#if needed}<button class="btn sm grey" onclick={() => (level = needed)}>{t("tal.setLevel", { n: needed })}</button>{/if}
          </div>
        {:else}
          <div class="hint">{t("tal.hint")}</div>
        {/if}
      </div>
      <button class="btn" onclick={reset} disabled={!spent}><Icon name="undo" size={15} />{t("tal.reset")}</button>
    </section>

    <div class="trees cls-{cls.token}">
      {#each tree.tabs as tab, ti (tab.id)}
        {@const pts = engine.tabPoints(tree, ranks, ti)}
        <section class="panel tree" aria-label={`${tab.name}, ${tn("tal.points", pts)}`}>
          <header class="tree-head">
            <span class="ticon">{#if iconUrl(tab.icon)}<img src={iconUrl(tab.icon)} alt="" onerror={() => iconFailed(tab.icon)} />{:else}<Icon name="spark" size={16} />{/if}</span>
            <h2 class="h-section">{tab.name}</h2>
            <span class="tpts num" data-testid="tab-points">{pts}</span>
          </header>
          <div class="grid" style:grid-template-columns={`repeat(${cols}, ${CELL}px)`} style:grid-template-rows={`repeat(${rows}, ${CELL}px)`}>
            <svg class="arrows" width={cols * (CELL + GAP_X) - GAP_X} height={rows * (CELL + GAP_Y) - GAP_Y} aria-hidden="true">
              {#each arrows(tree, ti) as a}
                <path class="line" class:met={a.met} d={a.d} />
                <path class="head" class:met={a.met} d={a.head} />
              {/each}
            </svg>
            {#each tab.talents as n, i (n.id)}
              {@const st = nodeState(tree, ti, i)}
              {@const r = ranks[ti][i]}
              <button
                class="node {st}"
                class:ability={n.ability}
                style:grid-row={n.row + 1}
                style:grid-column={n.col + 1}
                aria-label={`${n.name} ${r}/${n.ranks.length}${st === "locked" ? `, ${t("tal.locked")}` : ""}`}
                onclick={(e) => (e.shiftKey ? remove(ti, i) : add(ti, i))}
                oncontextmenu={(e) => {
                  e.preventDefault();
                  remove(ti, i);
                }}
                onkeydown={(e) => keydown(e, ti, i)}
                onmouseenter={() => (hover = { tab: ti, idx: i })}
                onmouseleave={() => (hover = null)}
                onfocus={() => (hover = { tab: ti, idx: i })}
                onblur={() => (hover = null)}
              >
                {#if iconUrl(n.icon)}<img src={iconUrl(n.icon)} alt="" onerror={() => iconFailed(n.icon)} />{:else}<span class="glyph"><Icon name={n.ability ? "rune" : "spark"} size={18} /></span>{/if}
                {#if st === "locked" && n.requires.some((q) => engine.rankOf(tree, ranks, q.id) < q.rank)}<span class="lock"><Icon name="lock" size={10} stroke={2.4} /></span>{/if}
                <span class="rank num">{r}/{n.ranks.length}</span>
              </button>
            {/each}
            {#if hover && hover.tab === ti}
              {@const n = tab.talents[hover.idx]}
              {@const r = ranks[ti][hover.idx]}
              {@const block = engine.canAddTalent(tree, ranks, level, ti, hover.idx)}
              {@const gates = unmet(tree, ti, n)}
              <div
                class="tip panel strong"
                role="tooltip"
                class:left={ti === tree.tabs.length - 1}
                class:up={n.row >= rows / 2}
                style:--x={`${n.col * (CELL + GAP_X)}px`}
                style:--y={`${n.row * (CELL + GAP_Y)}px`}
                style:--yb={`${(rows - n.row - 1) * (CELL + GAP_Y)}px`}
              >
                <div class="tip-head"><strong>{n.name}</strong>{#if n.ability}<span class="tag">{t("tal.ability")}</span>{/if}</div>
                <div class="dim num">{t("tal.rank", { r, max: n.ranks.length })}</div>
                {#if r > 0}<p>{n.ranks[r - 1].text}</p>{/if}
                {#if r < n.ranks.length}
                  {#if r > 0}<div class="next caps">{t("tal.nextRank")}</div>{/if}
                  <p class:dim={r > 0}>{n.ranks[r].text}</p>
                {/if}
                {#each gates as g}<div class="req">{g}</div>{/each}
                {#if !gates.length && block?.kind === "no-points"}<div class="req">{t("tal.noPointsAt", { n: level })}</div>{/if}
                {#if !block}<div class="hint">{t("tal.clickLearn")}{r > 0 ? ` · ${t("tal.rightUnlearn")}` : ""}</div>{:else if r > 0}<div class="hint">{t("tal.rightUnlearnCap")}</div>{/if}
              </div>
            {/if}
          </div>
        </section>
      {/each}
    </div>

    <section class="panel share">
      <div class="share-row">
        <div class="caps dim">{t("tal.buildCode")}</div>
        <code class="code mono" data-testid="talent-code">{code}</code>
        <button class="btn sm" onclick={() => copy(code, t("tal.buildCode"))}><Icon name="copy" size={14} />{t("tal.copyCode")}</button>
        <button class="btn sm" onclick={() => copy(`atherion://talents/${code}`, t("tal.launcherLink"))}><Icon name="external" size={14} />{t("tal.copyLink")}</button>
      </div>
      <form class="share-row" onsubmit={(e) => { e.preventDefault(); importCode(importText, true); }}>
        <label class="caps dim" for="talent-import">{t("tal.loadBuild")}</label>
        <input id="talent-import" class="input mono" placeholder={t("tal.importPlaceholder")} bind:value={importText} />
        <button class="btn sm primary" type="submit">{t("tal.load")}</button>
      </form>
      {#if importError}<div class="error-text" role="alert">{importError}</div>{/if}
      <div class="hint">{tree.source === "reborn" ? t("tal.sourceReborn") : t("tal.sourceStock")}</div>
    </section>
  {:else if !data || data.state === "loading" || data.state === "idle" || (data.state === "ready" && !data.tree)}
    <div class="trees" aria-busy="true">
      {#each [0, 1, 2] as _}<div class="skel tree-skel"></div>{/each}
    </div>
    <div class="hint center">{t("tal.reading")}</div>
  {:else}
    <section class="panel empty">
      <Icon name="book" size={28} />
      {#if data.state === "unavailable"}
        {t("tal.unavailable")}
      {:else if data.state === "noclient"}
        {t("tal.noClient")}
      {:else}
        {data.error ? t("tal.errorDetail", { error: data.error }) : t("tal.error")}
        <button class="btn" onclick={() => load(classId)}><Icon name="refresh" size={15} />{t("common.tryAgain")}</button>
      {/if}
    </section>
  {/if}
</div>

<style>
  .cls-chip :global(svg) { flex: none; }
  .cls-chip[aria-pressed="true"] :global(.cav) { color: var(--on-primary); filter: none; }
  .summary { display: flex; align-items: center; gap: 24px; padding: 12px 18px; flex-wrap: wrap; }
  .stat { display: grid; gap: 2px; }
  .big { font-size: 1.05rem; color: var(--text-2); }
  .big strong { font-size: 1.35rem; color: var(--text); font-family: var(--f-head); }
  .lvl select { height: 30px; width: 78px; padding: 0 8px; }
  .grow { flex: 1; min-width: 200px; }
  .warn { display: flex; align-items: center; gap: 8px; color: var(--warn); font-size: 0.86rem; flex-wrap: wrap; }

  .trees { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; align-items: start; }
  .tree { padding: 12px 14px 16px; display: grid; justify-items: center; gap: 12px; }
  .tree-head { display: flex; align-items: center; gap: 10px; width: 100%; }
  .tree-head .h-section { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .ticon { display: grid; place-items: center; width: 26px; height: 26px; border-radius: 3px; overflow: hidden; background: var(--surface-2); color: var(--text-3); box-shadow: 0 0 0 1px var(--line-2); flex: none; }
  .ticon img { width: 100%; height: 100%; display: block; }
  .tpts { min-width: 30px; padding: 2px 8px; border-radius: var(--r-xs); background: var(--control); color: var(--text); font-weight: 700; text-align: center; }

  .grid { position: relative; display: grid; column-gap: 18px; row-gap: 12px; }
  .arrows { position: absolute; left: 0; top: 0; pointer-events: none; overflow: visible; }
  .arrows .line { fill: none; stroke: var(--text-4); stroke-width: 2.5; }
  .arrows .head { fill: var(--text-4); }
  .arrows .line.met { stroke: var(--accent); }
  .arrows .head.met { fill: var(--accent); }

  .node {
    position: relative;
    width: 40px;
    height: 40px;
    padding: 0;
    border: 0;
    border-radius: var(--r-s);
    background: var(--surface-2);
    box-shadow: 0 0 0 2px var(--outline);
    cursor: pointer;
    transition: box-shadow var(--t-fast), filter var(--t-fast);
  }
  .node img { display: block; width: 100%; height: 100%; border-radius: var(--r-s); }
  .node.ability { border-radius: 50%; }
  .node.ability img { border-radius: 50%; }
  .glyph { display: grid; place-items: center; width: 100%; height: 100%; color: var(--cls, var(--text-2)); }
  .node.open { box-shadow: 0 0 0 2px var(--ok); }
  .node.partial { box-shadow: 0 0 0 2px var(--ok); }
  .node.maxed { box-shadow: 0 0 0 2px var(--accent); }
  .node.locked { filter: grayscale(1) brightness(0.55); cursor: default; }
  .node:hover:not(.locked), .node:focus-visible { box-shadow: 0 0 0 2px var(--text); outline: none; }
  .rank {
    position: absolute;
    right: -8px;
    bottom: -7px;
    min-width: 24px;
    padding: 0 4px;
    border-radius: var(--r-xs);
    background: var(--bg);
    color: var(--text-2);
    font-size: 0.68rem;
    font-weight: 700;
    line-height: 15px;
    box-shadow: 0 0 0 1px var(--line-2);
  }
  .node.open .rank, .node.partial .rank { color: var(--ok); }
  .node.maxed .rank { color: var(--accent); }
  .lock { position: absolute; left: -6px; top: -6px; display: grid; place-items: center; width: 16px; height: 16px; border-radius: 50%; background: var(--bg); color: var(--text-2); box-shadow: 0 0 0 1px var(--line-2); }

  .tip {
    position: absolute;
    z-index: 20;
    width: 280px;
    padding: 10px 12px;
    display: grid;
    gap: 4px;
    font-size: 0.84rem;
    pointer-events: none;
    left: calc(var(--x) + 52px);
    top: var(--y);
  }
  .tip.left { left: auto; right: calc(100% - var(--x) + 12px); }
  .tip.up { top: auto; bottom: var(--yb); }
  .tip p { margin: 2px 0 0; color: var(--text); line-height: 1.4; }
  .tip p.dim { color: var(--text-2); }
  .tip-head { display: flex; align-items: center; gap: 8px; font-size: 0.95rem; }
  .next { margin-top: 4px; font-size: 0.7rem; color: var(--text-3); }
  .req { color: var(--err-text); }
  .tip .hint { margin-top: 4px; }

  .share { padding: 12px 18px; display: grid; gap: 10px; }
  .share-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .share-row .caps { min-width: 96px; }
  .code { flex: 1; min-width: 160px; padding: 6px 10px; border-radius: var(--r-xs); background: var(--bg); color: var(--text); overflow-wrap: anywhere; }
  .share-row .input { flex: 1; min-width: 200px; height: 30px; }
  .tree-skel { height: 560px; }
  .center { text-align: center; }
  .empty { display: grid; justify-items: center; gap: 12px; padding: 40px 20px; text-align: center; color: var(--text-2); }

  @media (max-width: 820px) {
    .trees { grid-template-columns: 1fr; justify-items: center; }
    .tree { width: min(100%, 420px); }
  }
</style>
