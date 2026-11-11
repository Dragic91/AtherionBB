<script lang="ts">
  import "../app.css";
  import { onMount } from "svelte";
  import TitleBar from "$lib/components/TitleBar.svelte";
  import Rail from "$lib/components/Rail.svelte";
  import SidePanel from "$lib/components/SidePanel.svelte";
  import StatusBar from "$lib/components/StatusBar.svelte";
  import Home from "$lib/pages/Home.svelte";
  import News from "$lib/pages/News.svelte";
  import Addons from "$lib/pages/Addons.svelte";
  import SettingsPage from "$lib/pages/Settings.svelte";
  import Account from "$lib/pages/Account.svelte";
  import Setup from "$lib/pages/Setup.svelte";
  import Tools from "$lib/pages/Tools.svelte";
  import { checkNow, saveSettings, startEngine } from "$lib/engine";
  import { play } from "$lib/play.svelte";
  import { bootstrap, type Bootstrap, type Settings } from "$lib/bridge";
  import type { Page } from "$lib/types";

  let boot = $state<Bootstrap | null>(null);
  let page = $state<Page>("home");
  let profile = $state<"pristine" | "hd">("pristine");
  let error = $state("");

  onMount(async () => {
    try {
      boot = await bootstrap();
      page = boot.settings.startPage ?? "home";
      profile = boot.settings.activeProfile ?? "pristine";
      play.onSetup = () => (page = "setup");
      await startEngine();
      if ((boot.settings.profiles as Record<string, unknown> | undefined)?.[profile]) void checkNow(profile);
    } catch (e) {
      error = String((e as { message?: string }).message ?? e);
    }
  });

  let motionClass = $derived(
    boot?.settings.reducedMotion === "on" ? "reduced" : boot?.settings.reducedMotion === "off" ? "" : "motion-system",
  );

  function saved(s: Settings) {
    if (boot) boot.settings = s;
  }
</script>

<div class="frame {motionClass}" style:zoom={boot?.settings.uiScale ?? 1}>
  <TitleBar
    {profile}
    onprofile={async (p) => {
      profile = p;
      await saveSettings({ activeProfile: p });
      void checkNow(p);
    }}
    onaccount={() => (page = "account")}
  />
  <div class="body">
    <Rail {page} onnav={(p) => (page = p)} />
    <main class="page">
      {#if error}
        <p class="err">Startup failed: {error}</p>
      {:else if !boot}
        <p class="muted">Loading…</p>
      {:else if page === "home"}
        <Home />
      {:else if page === "news"}
        <News />
      {:else if page === "addons"}
        <Addons />
      {:else if page === "setup"}
        <Setup />
      {:else if page === "tools"}
        <Tools />
      {:else if page === "settings"}
        <SettingsPage
          settings={boot.settings}
          issues={boot.settingsIssues}
          configDir={boot.configDir}
          logDir={boot.logDir}
          onsaved={saved}
        />
      {:else}
        <Account />
      {/if}
    </main>
    <SidePanel />
  </div>
  <StatusBar version={boot?.version ?? "…"} channel={boot?.settings.channel ?? "stable"} />
</div>

<style>
  .frame { height: 100vh; display: grid; grid-template-rows: 56px 1fr 64px; background: var(--bg); }
  .body { display: grid; grid-template-columns: 168px 1fr 280px; min-height: 0; }
  .page { padding: 24px 28px; overflow: auto; min-width: 0; }
  .err { color: var(--err); }
</style>
