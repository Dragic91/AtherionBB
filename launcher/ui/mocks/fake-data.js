/* Shared fake data for the three design mocks AND the app preview (P16.2).
 * Plain script (no modules) so the mocks also open from file://. The app imports it for its
 * side effect and reads globalThis.BB_FAKE. Everything here is invented sample content. */
(function (g) {
  g.BB_FAKE = {
    launcher: { version: "0.1.0" },
    release: { version: "1.0.0", channel: "stable", verifiedAgo: "2 min ago", sizeUpdate: "184 MB" },
    profiles: [
      { id: "pristine", label: "Standard" },
      { id: "hd", label: "Ultra-HD" }
    ],
    account: { name: "THORGRIM", characters: 4 },
    realm: {
      name: "Bronzebeard - Warcraft Reborn",
      online: true,
      playersOnline: 3,
      uptime: "4 h 12 min",
      build: 12340,
      endpoint: "LAN"
    },
    news: [
      {
        id: "n-1-0-0",
        date: "2026-11-20",
        category: "release",
        title: "Release 1.0.0 — the hall is open",
        body: "The first full Bronzebeard release: all nine classes with Warcraft Reborn talents, the original realm card, and our own launcher with signed updates."
      },
      {
        id: "n-maint-1",
        date: "2026-11-18",
        category: "maintenance",
        title: "Maintenance Thursday 20:00",
        body: "The realm restarts for a database backup. Expected downtime: ten minutes."
      },
      {
        id: "n-hd",
        date: "2026-11-15",
        category: "news",
        title: "Ultra-HD profile available",
        body: "Pick the Ultra-HD profile in the header. It shares every common file with the standard profile, so it only costs the HD files."
      }
    ],
    whatsNew: [
      "Signed updates (ed25519) with one-click repair",
      "Standard and Ultra-HD profiles",
      "Realm status from the server itself"
    ],
    addons: [
      { id: "addon.questie", title: "Questie", category: "Quests", description: "Shows quest givers and objectives on the map.", enabled: true },
      { id: "addon.atlasloot", title: "AtlasLoot", category: "Loot", description: "Browse dungeon and raid loot tables.", enabled: false },
      { id: "addon.bb-ui-fixes", title: "Bronzebeard UI fixes", category: "Core", description: "Small interface fixes shipped with every release.", enabled: true, core: true }
    ],
    yourAddons: [{ folder: "MyBagsLayout", title: "My Bags Layout", version: "2.1" }],
    progress: {
      phases: [
        { id: "download", label: "Downloading", share: 0.7 },
        { id: "verify", label: "Verifying", share: 0.2 },
        { id: "apply", label: "Applying", share: 0.1 }
      ],
      totalBytes: 184 * 1024 * 1024,
      files: 37
    }
  };
})(typeof globalThis !== "undefined" ? globalThis : window);
