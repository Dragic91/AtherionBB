<script lang="ts">
  // Dressing room: one item from the world database worn by a default character of any race and sex, in 3D
  // (the shell builds the model from the player's own client, D-032).
  import * as engine from "$lib/engine";
  import { t } from "$lib/i18n";
  import { raceName } from "$lib/i18n/engine-text";
  import { TRY_ON_ENCHANTS, TRY_ON_RACES, tryOnGlows, tryOnQuery } from "$lib/model";
  import CharacterViewer from "./CharacterViewer.svelte";
  import Modal from "./Modal.svelte";

  let { itemId, onclose }: { itemId: number; onclose: () => void } = $props();

  type Item = Awaited<ReturnType<typeof engine.dbItem>>;
  let item = $state<Item>(null);
  let loading = $state(true);
  let race = $state(1);
  let female = $state(false);
  /** enchant glow preview on a weapon (SpellItemEnchantment id, 0 = none) */
  let enchant = $state(0);

  $effect(() => {
    const id = itemId;
    loading = true;
    engine.dbItem(id).then((d) => {
      if (id !== itemId) return;
      item = d;
      loading = false;
    });
  });

  const glows = $derived(!!item && tryOnGlows(item.inventoryType));
  const query = $derived(item ? tryOnQuery(race, female, item.inventoryType, item.displayId, glows ? enchant : 0) : null);
</script>

<Modal title={item?.name ?? t("dressing.title")} eyebrow={t("dressing.title")} {onclose} width={620}>
  <div class="dr">
    <div class="opts">
      <label class="field">
        <span>{t("dressing.race")}</span>
        <select class="input" bind:value={race}>
          {#each TRY_ON_RACES as [id, key]}<option value={id}>{raceName(key)}</option>{/each}
        </select>
      </label>
      {#if glows}
        <label class="field">
          <span>{t("dressing.enchant")}</span>
          <select class="input" bind:value={enchant}>
            <option value={0}>{t("dressing.enchant.none")}</option>
            {#each TRY_ON_ENCHANTS as [id, key]}<option value={id}>{t(key)}</option>{/each}
          </select>
        </label>
      {/if}
      <div class="sex" role="group" aria-label={t("dressing.race")}>
        <button class="chip" aria-pressed={!female} onclick={() => (female = false)}>{t("dressing.male")}</button>
        <button class="chip" aria-pressed={female} onclick={() => (female = true)}>{t("dressing.female")}</button>
      </div>
    </div>
    <div class="stage">
      {#if loading}
        <p class="msg">{t("dressing.loading")}</p>
      {:else if !query}
        <p class="msg">{t("dressing.none")}</p>
      {:else}
        <CharacterViewer {query} name={item?.name ?? ""} />
      {/if}
    </div>
  </div>
</Modal>

<style>
  .dr { display: grid; gap: 12px; }
  .opts { display: flex; align-items: flex-end; gap: 12px; flex-wrap: wrap; }
  .field { display: grid; gap: 4px; font-size: 0.8rem; color: var(--text-3); }
  .field select { min-width: 180px; }
  .sex { display: flex; gap: 6px; }
  .stage { height: 440px; }
  .msg { display: grid; place-items: center; height: 100%; margin: 0; color: var(--text-3); }
</style>
