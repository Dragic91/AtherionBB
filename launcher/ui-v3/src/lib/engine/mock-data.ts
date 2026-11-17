// Sample content for the mock engine (`vite --mode mock` only; the real bundle never imports this file).
// Nothing here is real player data. News, release and patch-note texts are modelled on the project's real work
// (website/dist-feed/news.json, docs/PROGRESS.md) instead of invented lore, so screenshots stay plausible; the
// "Mock" pill (bottom-left) marks every mock screen.
import type {
  AddonCatalog,
  AddonEntry,
  AddonProfile,
  ArmoryResult,
  CarouselSlide,
  CharacterFull,
  Component,
  DbResult,
  DeletedCharacter,
  DevFeedEntry,
  Diagnostics,
  ErrorCodeHelp,
  Friend,
  FullSettings,
  NewsItem,
  PatchNote,
  Release,
  SavedAccount,
  Screenshot,
  UserAddon,
  WtfBackup,
} from "./types";

const H = 3600_000;
const D = 24 * H;
export const NOW = Date.now();

export const defaultSettings: FullSettings = {
  schemaVersion: 1,
  language: "en",
  languageSelected: true,
  startPage: "home",
  launchBehavior: "minimize",
  autoLaunchAfterUpdate: true,
  rememberLogin: true,
  lastAccountName: "THORGRIM",
  ascensionHdPatches: true,
  clearCacheOnLaunch: false,
  graphicsCompatibility: false,
  disableGraphicsEnhancements: false,
  fixConfigRealmlist: true,
  prefillAccountName: false,
  autoLogin: true,
  autoEnterWorld: false,
  extraLaunchArgs: [],
  reducedMotion: "system",
  sound: true,
  theme: "dark",
  uiScale: 1,
  channel: "stable",
  pinnedVersion: null,
  activeProfile: "pristine",
  profiles: {
    pristine: { path: "D:\\Games\\Atherion\\Standard", components: ["addon.questie", "addon.bb-ui"] },
    hd: { path: "D:\\Games\\Atherion\\Ultra-HD", components: ["addon.bb-ui", "hd.reshade"] },
  },
  libraryRoot: "D:\\Games\\Atherion",
  feedUrl: "https://feed.bronzebeard.lan",
  feedCaPin: null,
  realmEndpointOverride: null,
  autoCheckUpdates: true,
  checkIntervalMinutes: 60,
  maxParallelDownloads: 4,
  bandwidthLimitKbps: 0,
  allowHardLinks: true,
  autoUpdateLauncher: true,
  notifyOnRelease: true,
  logLevel: "info",
  dismissedNotices: [],
  window: { x: null, y: null, w: 1280, h: 800, maximized: false },
  startWithWindows: false,
  startMinimized: true,
  closeBehavior: "ask",
  launchBehaviorAsked: false,
  limitWhilePlayingKbps: 2048,
  updateSchedule: { enabled: false, from: "02:00", to: "06:00" },
  backgroundDownloads: true,
  autoPredownload: true,
  windowMode: "fullscreen",
  resolution: "2560x1440",
  syncWtfBetweenPcs: false,
  autoUpdateAddons: true,
  returnToLauncherOnExit: true,
  fontScale: 1,
  feedAutoDetect: true,
  wineRunner: "auto",
  wineCommand: "",
  winePrefix: "",
  wineDxvkHudOff: true,
};

export const news: NewsItem[] = [
  {
    id: "n-restoration",
    date: "2026-11-11",
    category: "news",
    title: "Welcome to Atherion",
    summary: "Warcraft Reborn for the nine original classes on a level-60 world. Create your account and log in.",
    body: "# Welcome to Atherion\n\nAtherion is Warcraft Reborn for the nine original classes: Wrath of the Lich King class kits and talent trees on a Vanilla+ world capped at level 60.\n\n- Create your account on the website\n- Install the Atherion launcher: it downloads and updates the game for you\n- Log in and pick your class",
    image: "realm-bronzebeard",
  },
  {
    id: "n-connect",
    date: "2026-11-11",
    category: "news",
    title: "How to connect",
    summary: "Download the Atherion launcher: it installs the game, keeps it up to date and connects you to the realm.",
    body: "# How to connect\n\n1. Create your account on the website.\n2. Download and run the Atherion launcher. It installs the game for you and keeps it up to date.\n3. Sign in and press **Play**. The launcher points the game at the realm for you.\n\n> Stuck at the realm list? Run *Repair* from the gear menu next to Play.",
    image: "map-ironforge",
  },
  {
    id: "n-hd",
    date: "2026-11-08",
    category: "news",
    title: "Ultra-HD client profile",
    summary: "A second profile with HD textures, models and DXVK. Your Standard client stays untouched.",
    body: "# Ultra-HD client profile\n\nThe **Ultra-HD** profile installs the Ultra-HD pack (HD textures and models, DXVK) next to your Standard profile.\n\n- Switch profiles in *Game version & account*\n- The baseline client is copied once and never written to\n- Keybinds and macros stay per profile",
    image: "ls-molten-core",
  },
  {
    id: "n-maint",
    date: "2026-11-07",
    category: "maintenance",
    title: "Thursday maintenance: database backup",
    summary: "The realm restarts Thursday at 20:00 for a ten-minute backup window.",
    body: "# Thursday maintenance\n\nThe realm restarts **Thursday 20:00** for a database backup. Expected downtime: *ten minutes*.\n\n- Characters are saved before the restart (graceful shutdown)\n- Logging in during the window shows *Login server only*",
    image: "ls-deeprun-tram",
  },
  {
    id: "n-reborn",
    date: "2026-11-04",
    category: "news",
    title: "Warcraft Reborn: the nine original classes",
    summary: "Character creation offers the stock nine classes with their Reborn spells and tooltips.",
    body: "# Warcraft Reborn\n\nThe realm runs as **Warcraft Reborn**: the original nine classes with their Reborn spell set.\n\n- Wrath of the Lich King talent trees\n- New talents from level 10",
    image: "map-dunmorogh",
  },
  {
    id: "n-feed",
    date: "2026-10-30",
    category: "release",
    title: "Signed updates and one-click repair",
    summary: "Every release is signed; Verify and Repair fix a damaged client without a full download.",
    body: "# Signed updates\n\nEvery release on the private feed is signed (ed25519). The launcher refuses anything else.\n\n- *Verify* hashes the whole client\n- *Repair* downloads only damaged files",
    image: "ls-blackrock-depths",
  },
];

export const slides: CarouselSlide[] = [
  {
    id: "s1",
    kicker: "Atherion",
    title: "Welcome to Atherion",
    body: "Classic+ for the nine original classes: Wrath of the Lich King class kits on a level-60 world.",
    image: "realm-bronzebeard",
    cta: "Read more",
    newsId: "n-restoration",
  },
  {
    id: "s2",
    kicker: "Getting started",
    title: "Connect in one click",
    body: "The launcher installs the game, keeps your files verified and up to date, and starts it with one click.",
    image: "map-ironforge",
    cta: "How to connect",
    newsId: "n-connect",
  },
  {
    id: "s3",
    kicker: "Ultra-HD",
    title: "Azeroth in Ultra-HD",
    body: "HD textures, models and DXVK in a second profile. Your Standard client stays exactly as it is.",
    image: "ls-molten-core",
    cta: "Learn more",
    newsId: "n-hd",
  },
  {
    id: "s4",
    kicker: "Warcraft Reborn",
    title: "Nine classes, reborn",
    body: "The original nine classes with their Reborn spells and tooltips, verified one by one on our realm.",
    image: "map-dunmorogh",
    cta: "Learn more",
    newsId: "n-reborn",
  },
];

export const releases: Release[] = [
  { version: "1.2.0", channel: "stable", sequence: 21, createdAt: "2026-11-10T18:00:00Z", sizeBytes: 193_986_560, notes: "Reborn tooltip fixes, Ultra-HD profile update, faster verify.", rollbackOf: null, installed: false },
  { version: "1.1.3", channel: "stable", sequence: 20, createdAt: "2026-10-30T18:00:00Z", sizeBytes: 22_020_096, notes: "Hotfix: realm card text, dwarf priest Fear Ward cooldown.", rollbackOf: null, installed: true },
  { version: "1.1.2", channel: "stable", sequence: 19, createdAt: "2026-10-22T18:00:00Z", sizeBytes: 8_388_608, notes: "Hotfix: Reborn rogue combo points.", rollbackOf: null, installed: false },
  { version: "1.1.0", channel: "stable", sequence: 17, createdAt: "2026-10-12T18:00:00Z", sizeBytes: 412_090_368, notes: "Ultra-HD profile, addon components, signed realm.json.", rollbackOf: null, installed: false },
  { version: "1.0.0", channel: "stable", sequence: 12, createdAt: "2026-09-28T18:00:00Z", sizeBytes: 46_170_898_432, notes: "First full Atherion client release.", rollbackOf: null, installed: false },
];

export const patchNotes: PatchNote[] = [
  {
    version: "1.2.0", date: "2026-11-10", title: "Reborn tooltips and faster verify", tags: ["Fix", "Client", "Launcher"],
    items: [
      "Reborn talent tooltips show exact values at every rank.",
      "Launcher: verify hashes several files in parallel; a full client check takes about a minute on SSD.",
      "Ultra-HD profile: updated DXVK build.",
      "Realm card shows the full Warcraft Reborn description.",
    ],
  },
  {
    version: "1.1.3", date: "2026-10-30", title: "Hotfix", tags: ["Fix", "Server"],
    items: ["Realm card description text fixed.", "Fear Ward cooldown matches the tooltip (3 min)."],
  },
  {
    version: "1.1.2", date: "2026-10-22", title: "Rogue hotfix", tags: ["Fix", "Balance"],
    items: ["Reborn rogue: combo points no longer reset on target swap."],
  },
  {
    version: "1.1.0", date: "2026-10-12", title: "Profiles & Add-ons", tags: ["Feature", "Launcher", "Client"],
    items: ["Standard and Ultra-HD client profiles.", "Add-ons are signed manifest components.", "Signed realm.json with LAN/Tailscale auto-selection."],
  },
  {
    version: "1.0.0", date: "2026-09-28", title: "First release", tags: ["Feature", "Server", "Client", "Launcher"],
    items: ["First Atherion client release.", "Our own launcher with ed25519-signed updates."],
  },
];

export const devFeed: DevFeedEntry[] = [
  { id: "d1", date: "2026-11-10", title: "Release 1.2.0 shipped to the stable channel", version: "1.2.0" },
  { id: "d2", date: "2026-11-07", title: "Talent tooltip values generated from server data", version: "1.2.0" },
  { id: "d3", date: "2026-11-03", title: "Verify hashes in parallel (min(4, cores) readers)", version: "1.2.0" },
  { id: "d4", date: "2026-10-30", title: "Realm card description fixed", version: "1.1.3" },
  { id: "d5", date: "2026-10-22", title: "Rogue combo-point hotfix", version: "1.1.2" },
];

export const components: Component[] = [
  { id: "addon.bb-ui", title: "Atherion UI Fixes", description: "Interface fixes shipped with every release. Required.", category: "Core", dependsOn: [], profiles: ["pristine", "hd"], enabled: true, core: true, sizeBytes: 412_000, version: "1.2.0" },
  { id: "addon.questie", title: "Questie", description: "Quest givers, objectives and turn-ins on your map and minimap.", category: "Quests", dependsOn: [], profiles: ["pristine", "hd"], enabled: true, core: false, sizeBytes: 21_400_000, version: "9.4.1" },
  { id: "addon.atlasloot", title: "AtlasLoot", description: "Browse loot tables for every dungeon and raid.", category: "Loot", dependsOn: ["addon.libs"], profiles: ["pristine", "hd"], enabled: false, core: false, sizeBytes: 14_100_000, version: "6.2.0" },
  { id: "addon.libs", title: "Ace3 Libraries", description: "Shared libraries used by several addons.", category: "Library", dependsOn: [], profiles: ["pristine", "hd"], enabled: false, core: false, sizeBytes: 1_900_000, version: "3.0.14" },
  { id: "addon.details", title: "Details! Damage Meter", description: "Damage, healing and threat meters with fight history.", category: "Combat", dependsOn: ["addon.libs"], profiles: ["pristine", "hd"], enabled: false, core: false, sizeBytes: 6_600_000, version: "2.1.8" },
  { id: "addon.bagnon", title: "Bagnon", description: "All your bags in one window, with search.", category: "Interface", dependsOn: [], profiles: ["pristine", "hd"], enabled: true, core: false, sizeBytes: 2_300_000, version: "8.1.3" },
  { id: "hd.reshade", title: "ReShade Preset", description: "Cinematic colour grade and sharpening for Ultra-HD.", category: "Graphics", dependsOn: [], profiles: ["hd"], enabled: false, core: false, sizeBytes: 9_800_000, version: "6.6.1" },
];

export const addonUpdates = [{ id: "addon.questie", from: "9.4.0", to: "9.4.1" }, { id: "addon.bagnon", from: "8.1.2", to: "8.1.3" }];

export const addonProfiles: AddonProfile[] = [
  { id: "ap-lvl", name: "Levelling", components: ["addon.bb-ui", "addon.questie", "addon.bagnon"], active: true },
  { id: "ap-raid", name: "Raiding", components: ["addon.bb-ui", "addon.details", "addon.libs", "addon.atlasloot"], active: false },
  { id: "ap-min", name: "Minimal", components: ["addon.bb-ui"], active: false },
];

export const userAddons: UserAddon[] = [
  { folder: "MyBagsLayout", title: "My Bags Layout", version: "2.1", notes: "Personal bag layout" },
  { folder: "OmniCC", title: "OmniCC", version: "1.4.2", notes: "Cooldown count for everything" },
  { folder: "Questie", title: "Questie (old copy)", version: "9.1.0", notes: "Collides with the managed Questie component" },
];

export const characters: CharacterFull[] = [
  { guid: 1, name: "Thorgrim", level: 60, race: "Dwarf", cls: "paladin", faction: "Alliance", zone: "Ironforge", guild: "Anvilmar Wardens", online: true, playedSec: 1_314_000, gold: 1_284, honorKills: 2_410, achievements: 118, honor: 8_420, arena: 0, lastSeen: NOW, pendingService: null, itemLevel: 71 },
  { guid: 2, name: "Brannoc", level: 60, race: "Dwarf", cls: "hunter", faction: "Alliance", zone: "Searing Gorge", guild: "Anvilmar Wardens", online: false, playedSec: 902_000, gold: 643, honorKills: 1_102, achievements: 86, honor: 3_100, arena: 0, lastSeen: NOW - 2 * D, pendingService: null, itemLevel: 66 },
  { guid: 3, name: "Hildra", level: 47, race: "Dwarf", cls: "priest", faction: "Alliance", zone: "The Hinterlands", guild: null, online: false, playedSec: 441_000, gold: 212, honorKills: 88, achievements: 41, honor: 400, arena: 0, lastSeen: NOW - 5 * H, pendingService: "rename", itemLevel: 44 },
  { guid: 4, name: "Kazrek", level: 34, race: "Orc", cls: "warrior", faction: "Horde", zone: "Stranglethorn Vale", guild: "Iron Horde Remnant", online: false, playedSec: 198_000, gold: 41, honorKills: 312, achievements: 22, honor: 610, arena: 0, lastSeen: NOW - 40 * D, pendingService: null, itemLevel: 31 },
  { guid: 5, name: "Emberly", level: 58, race: "Gnome", cls: "mage", faction: "Alliance", zone: "Burning Steppes", guild: "Anvilmar Wardens", online: false, playedSec: 760_000, gold: 905, honorKills: 640, achievements: 77, honor: 2_200, arena: 0, lastSeen: NOW - 1 * D, pendingService: null, itemLevel: 62 },
  { guid: 6, name: "Durnhal", level: 22, race: "Dwarf", cls: "shaman", faction: "Alliance", zone: "Wetlands", guild: null, online: false, playedSec: 88_000, gold: 9, honorKills: 0, achievements: 9, honor: 0, arena: 0, lastSeen: NOW - 3 * D, pendingService: null, itemLevel: 19 },
  { guid: 7, name: "Vexa", level: 60, race: "Undead", cls: "warlock", faction: "Horde", zone: "Undercity", guild: "Iron Horde Remnant", online: false, playedSec: 1_020_000, gold: 2_310, honorKills: 3_904, achievements: 131, honor: 11_500, arena: 0, lastSeen: NOW - 9 * D, pendingService: null, itemLevel: 73 },
  { guid: 8, name: "Rokka", level: 15, race: "Troll", cls: "rogue", faction: "Horde", zone: "Durotar", guild: null, online: false, playedSec: 31_000, gold: 2, honorKills: 0, achievements: 4, honor: 0, arena: 0, lastSeen: NOW - 61 * D, pendingService: null, itemLevel: 12 },
  { guid: 9, name: "Oakhorn", level: 52, race: "Tauren", cls: "druid", faction: "Horde", zone: "Feralas", guild: "Iron Horde Remnant", online: false, playedSec: 610_000, gold: 388, honorKills: 980, achievements: 64, honor: 1_900, arena: 0, lastSeen: NOW - 12 * H, pendingService: "customize", itemLevel: 54 },
];

export const deletedCharacters: DeletedCharacter[] = [
  { guid: 31, name: "Grumbol", level: 12, cls: "warrior", race: "Dwarf", deletedAt: NOW - 4 * D, purgeAt: NOW + 26 * D },
  { guid: 32, name: "Tinkerwiz", level: 8, cls: "mage", race: "Gnome", deletedAt: NOW - 21 * D, purgeAt: NOW + 9 * D },
];

export const savedAccounts: SavedAccount[] = [
  { name: "THORGRIM", lastUsed: NOW, avatar: "", active: true },
  { name: "BRANNOC_ALT", lastUsed: NOW - 3 * D, avatar: "", active: false },
  { name: "TESTREALM", lastUsed: NOW - 20 * D, avatar: "", active: false },
];

export const friends: Friend[] = [
  { id: "f1", name: "Brannoc", avatar: "", cls: "hunter", presence: "playing", status: "Playing Atherion · Lvl 60 Dwarf Hunter · Searing Gorge", favorite: true },
  { id: "f2", name: "Hildegard", avatar: "", cls: "priest", presence: "online", status: "In the launcher", favorite: true },
  { id: "f3", name: "Tarvo", avatar: "", cls: "rogue", presence: "away", status: "Away · 12 min", favorite: false },
  { id: "f4", name: "Ysolde", avatar: "", cls: "mage", presence: "dnd", status: "In a dungeon: do not disturb", favorite: false },
  { id: "f5", name: "Grimwald", avatar: "", cls: "warrior", presence: "offline", status: "Last seen 2 days ago", favorite: false },
  { id: "f6", name: "Kettleby", avatar: "", cls: "warlock", presence: "offline", status: "Last seen 1 week ago", favorite: false },
];

export const chat = [
  { id: "c1", from: "Brannoc", text: "Blackrock Depths tonight? We still need a healer.", at: NOW - 18 * 60_000, mine: false },
  { id: "c2", from: "me", text: "Updating to 1.2.0 now, ten minutes.", at: NOW - 16 * 60_000, mine: true },
  { id: "c3", from: "Brannoc", text: "Bring Fear Ward for the Emperor.", at: NOW - 15 * 60_000, mine: false },
];

// displayId = the item's item_template.displayid in bb_world (looked up 2026-11-17); enchantId values are
// INFERRED mock picks (1900 Crusader, 1891 +4 All Stats chest), 0 = no enchant.
const eq = (slot: string, item: string, quality: ArmoryResult["equipment"][number]["quality"], itemLevel: number, itemId: number, icon: string | undefined, displayId: number, enchantId = 0) => ({ slot, item, quality, itemLevel, itemId, icon, displayId, enchantId });

export const armory: ArmoryResult[] = [
  {
    name: "Thorgrim", level: 60, race: "Dwarf", cls: "paladin", guild: "Anvilmar Wardens", zone: "Ironforge", itemLevel: 71, achievementPoints: 1180, lastSeen: NOW,
    equipment: [
      eq("Head", "Lionheart Helm", "epic", 72, 12640, "lionheart-helm", 17805), eq("Shoulder", "Pauldrons of Might", "epic", 66, 16868, "pauldrons-might", 24469),
      eq("Chest", "Breastplate of Wrath", "epic", 76, 16966, "breastplate-wrath", 27266, 1891), eq("Hands", "Gauntlets of Might", "epic", 66, 16863, "gauntlets-might", 24467),
      eq("Legs", "Legplates of Wrath", "epic", 76, 16962, "legplates-wrath", 27269), eq("Two-hand", "Sulfuras, Hand of Ragnaros", "legendary", 80, 17182, "sulfuras", 23543, 1900),
    ],
    appearance: { skin: 3, face: 5, hairStyle: 7, hairColor: 2, facialStyle: 4 }, gender: "male",
  },
  {
    name: "Brannoc", level: 60, race: "Dwarf", cls: "hunter", guild: "Anvilmar Wardens", zone: "Searing Gorge", itemLevel: 66, achievementPoints: 860, lastSeen: NOW - 2 * D,
    equipment: [eq("Head", "Beaststalker's Cap", "rare", 60, 16677, "beaststalker-cap", 24842), eq("Ranged", "Rhok'delar", "legendary", 75, 18713, "rhokdelar", 24770), eq("Chest", "Beaststalker's Tunic", "rare", 60, 16674, "beaststalker-tunic", 24834, 1891)],
    appearance: { skin: 1, face: 2, hairStyle: 4, hairColor: 6, facialStyle: 1 }, gender: "male",
  },
  {
    name: "Ysolde", level: 60, race: "Dwarf", cls: "priest", guild: "Anvilmar Wardens", zone: "Blackrock Depths", itemLevel: 74, achievementPoints: 1420, lastSeen: NOW - 3 * H,
    equipment: [eq("Head", "Circlet of Prophecy", "epic", 76, 16813, "circlet-prophecy", 24803), eq("Main hand", "Benediction", "epic", 75, 18608, "benediction", 24779)],
    appearance: { skin: 2, face: 6, hairStyle: 3, hairColor: 1, facialStyle: 0 }, gender: "female",
  },
  {
    name: "Gimbrand", level: 41, race: "Gnome", cls: "warlock", guild: null, zone: "Arathi Highlands", itemLevel: 38, achievementPoints: 210, lastSeen: NOW - 6 * D,
    equipment: [eq("Head", "Embersilk Coronet", "uncommon", 40, 14228, "embersilk-coronet", 20526)],
    appearance: { skin: 0, face: 3, hairStyle: 5, hairColor: 3, facialStyle: 2 }, gender: "male",
  },
];

export const dbResults: DbResult[] = [
  { type: "item", id: 17182, name: "Sulfuras, Hand of Ragnaros", subtitle: "Two-hand Mace · Legendary", quality: "legendary", level: 80, icon: "sulfuras" },
  { type: "item", id: 18713, name: "Rhok'delar, Longbow of the Ancient Keepers", subtitle: "Bow · Legendary", quality: "legendary", level: 75, icon: "rhokdelar" },
  { type: "item", id: 12640, name: "Lionheart Helm", subtitle: "Plate Helm · Epic", quality: "epic", level: 72, icon: "lionheart-helm" },
  { type: "item", id: 18608, name: "Benediction", subtitle: "Staff · Epic", quality: "epic", level: 75, icon: "benediction" },
  { type: "item", id: 16966, name: "Breastplate of Wrath", subtitle: "Plate Chest · Epic", quality: "epic", level: 76, icon: "breastplate-wrath" },
  { type: "quest", id: 313, name: "The Grizzled Den", subtitle: "Quest · Dun Morogh · Level 7", level: 7, icon: "quest" },
  { type: "npc", id: 2784, name: "King Magni Bronzebeard", subtitle: "NPC · Ironforge · Boss", level: 63, icon: "npc-magni" },
  { type: "spell", id: 1_106_346, name: "Fear Ward (Reborn)", subtitle: "Spell · Priest · Dwarf racial", level: 20, icon: "fear-ward" },
  { type: "spell", id: 1_120_271, name: "Judgement (Reborn)", subtitle: "Spell · Paladin", level: 4, icon: "judgement" },
  { type: "zone", id: 1, name: "Dun Morogh", subtitle: "Zone · Eastern Kingdoms · 1–10", icon: "zone-dun-morogh" },
  { type: "zone", id: 1537, name: "Ironforge", subtitle: "City · Eastern Kingdoms", icon: "zone-ironforge" },
];

export const screenshots: Screenshot[] = [
  { id: "ss1", file: "WoWScrnShot_111026_204512.jpg", image: "ls-eastern-kingdoms", takenAt: NOW - 1 * D, tags: ["landscape", "dun morogh"], note: "First snow on the pass.", sizeBytes: 2_100_000, posted: true },
  { id: "ss2", file: "WoWScrnShot_110926_221044.jpg", image: "ls-blackrock-depths", takenAt: NOW - 2 * D, tags: ["blackrock depths", "dungeon"], note: "", sizeBytes: 1_800_000, posted: false },
  { id: "ss3", file: "WoWScrnShot_110526_190312.jpg", image: "ls-deeprun-tram", takenAt: NOW - 6 * D, tags: ["ironforge"], note: "The great hall at night.", sizeBytes: 2_400_000, posted: false },
  { id: "ss4", file: "WoWScrnShot_110226_081100.jpg", image: "ls-zulgurub", takenAt: NOW - 9 * D, tags: ["landscape", "night"], note: "", sizeBytes: 2_000_000, posted: false },
  { id: "ss5", file: "WoWScrnShot_102826_174455.jpg", image: "ls-snowgrave", takenAt: NOW - 14 * D, tags: ["kharanos"], note: "", sizeBytes: 1_700_000, posted: true },
  { id: "ss6", file: "WoWScrnShot_102126_120030.jpg", image: "ls-ahnqiraj", takenAt: NOW - 21 * D, tags: ["landscape"], note: "Frozen falls north of the lake.", sizeBytes: 2_300_000, posted: false },
  { id: "ss7", file: "WoWScrnShot_101526_231500.jpg", image: "ls-uldaman", takenAt: NOW - 27 * D, tags: ["uldaman"], note: "", sizeBytes: 1_500_000, posted: false },
  { id: "ss8", file: "WoWScrnShot_101026_101010.jpg", image: "ls-molten-core", takenAt: NOW - 32 * D, tags: ["molten core"], note: "", sizeBytes: 1_900_000, posted: false },
];

export const wtfBackups: WtfBackup[] = [
  { id: "w3", createdAt: NOW - 2 * H, sizeBytes: 4_800_000, files: 412, label: "Before 1.2.0 update", profile: "pristine" },
  { id: "w2", createdAt: NOW - 8 * D, sizeBytes: 4_600_000, files: 398, label: "Weekly (automatic)", profile: "pristine" },
  { id: "w1", createdAt: NOW - 15 * D, sizeBytes: 4_100_000, files: 377, label: "Raid UI layout", profile: "hd" },
];

export const errorCodes: ErrorCodeHelp[] = [
  { code: "BB-FEED-401", title: "Feed sign-in expired", fix: "Sign in again on the Account page. Your files are safe; the launcher just needs a fresh feed token." },
  { code: "BB-FEED-DNS", title: "Feed not found", fix: "Check that you are on the home network or Tailscale is connected. Diagnostics → Network shows which address was tried." },
  { code: "BB-SIG-INVALID", title: "Release signature invalid", fix: "Do not continue. The update was not signed by Atherion. Export diagnostics and tell the owner." },
  { code: "BB-DISK-FULL", title: "Not enough disk space", fix: "Free the amount shown in the message, or move the library to another drive in Settings → Game." },
  { code: "BB-LOCKED", title: "A game file is in use", fix: "Close the game (and any tool reading its folder), then press Retry. Nothing was changed — the update rolled back." },
  { code: "BB-HASH", title: "Download corrupted", fix: "Press Retry. The file is fetched again automatically; if it repeats, check your network or disable the bandwidth limiter." },
  { code: "BB-GAME-RUNNING", title: "Game already running", fix: "Atherion is already open. Switch to it, or close it before updating." },
  { code: "BB-DBC-MISMATCH", title: "Client and server data differ", fix: "Update the client to the release the realm expects. Playing with mismatched data causes missing spells and items." },
];

export const diagnostics: Diagnostics = {
  system: [
    { label: "Launcher", value: "0.2.0 (stable) · Tauri 2.12 · WebView2 142" },
    { label: "Client release", value: "1.1.3 · seq 20 · Standard" },
    { label: "Windows", value: "Windows 11 Pro 26300 (x64)" },
    { label: "CPU", value: "AMD Ryzen 7 7800X3D · 8 cores / 16 threads" },
    { label: "Memory", value: "32 GB" },
    { label: "GPU", value: "NVIDIA GeForce RTX 4070 · driver 581.42" },
    { label: "Disk D:", value: "412 GB free of 1.82 TB · NTFS · hard links OK" },
    { label: "Feed", value: "feed.bronzebeard.lan (LAN) · TLS pinned CA" },
  ],
  checks: [
    { id: "feed", label: "Feed reachable", status: "ok", detail: "LAN endpoint answered in 3 ms" },
    { id: "tls", label: "TLS certificate", status: "ok", detail: "Pinned CA matches" },
    { id: "sig", label: "Release signature", status: "ok", detail: "ed25519 · key bb-feed-2026a" },
    { id: "auth", label: "Auth server (3724)", status: "ok", detail: "Open · 2 ms" },
    { id: "world", label: "World server (8085)", status: "ok", detail: "Open · 2 ms" },
    { id: "dbc", label: "Client/server data match", status: "ok", detail: "dbcSet 3f9c…a21e on both sides" },
    { id: "journal", label: "Update journal", status: "ok", detail: "Clean — no unfinished transaction" },
    { id: "mpq", label: "Foreign archives", status: "warn", detail: "Data\\patch-Z.MPQ is not from our release (no DBC overrides)" },
    { id: "space", label: "Free space", status: "ok", detail: "412 GB free; next update needs 185 MB" },
  ],
  logTail: [
    { ts: "20:41:02.118", level: "INFO", target: "bb_update::plan", msg: "fast plan: 37 changed, 41 112 up to date (1.4 s)" },
    { ts: "20:41:02.121", level: "INFO", target: "bb_update::download", msg: "4 workers, largest first: Data/patch-BB.MPQ (96.2 MB)" },
    { ts: "20:41:09.533", level: "WARN", target: "bb_update::download", msg: "retry 1/5 objects/9f3c… after stall (30 s watchdog)" },
    { ts: "20:41:15.004", level: "INFO", target: "bb_client::realm", msg: "realm endpoint lan → 192.168.1.40:3724 (2 ms)" },
    { ts: "20:41:15.006", level: "DEBUG", target: "bb_api::session", msg: "session valid until 2026-12-11 (token redacted)" },
    { ts: "20:42:31.880", level: "INFO", target: "bb_update::apply", msg: "committed 1.2.0 (37 renames, 0 rollbacks)" },
  ],
  exportContents: [
    "logs/launcher-20261111.jsonl (412 KB)",
    "logs/launcher-20261110.jsonl (1.1 MB)",
    "settings.redacted.json",
    "profiles/pristine/state.json",
    "profiles/pristine/verify-report.json",
    "network/feed-and-realm-probe.txt",
    "system/os-cpu-ram-gpu.txt",
    "system/free-space.txt",
    "client/Errors/ (newest 3)",
    "client/Logs/ (newest 3)",
  ],
};

// ---- the player's own add-ons (Interface\AddOns + WTF AddOns.txt), invented sample folders
const ua = (folder: string, o: Partial<AddonEntry> = {}): AddonEntry => ({
  folder, hasToc: true, title: folder, notes: "", version: "", author: "", interface: 30300, deps: [], optionalDeps: [],
  savedVariables: [], savedVariablesPerCharacter: [], loadOnDemand: false, defaultEnabled: true, managed: false, component: null,
  outdated: false, tooNew: false, missingDeps: [], dependents: [], ...o,
});
export const ADDON_REALM = "Atherion - Warcraft Reborn";
export const addonCatalog: AddonCatalog = {
  interface: 30300,
  gameRunning: false,
  addons: [
    ua("AtherionUI", { title: "Atherion UI Fixes", notes: "Interface fixes shipped with every release", version: "1.2.0", managed: true }),
    ua("Bagnon", { notes: "Single window displays for your inventory and bank", version: "1.7.6", author: "Tuller", savedVariables: ["BagnonGlobalSettings"], dependents: ["Bagnon_Config", "Bagnon_Forever"] }),
    ua("Bagnon_Config", { title: "Bagnon Config", notes: "Options panel for Bagnon", version: "1.7.6", author: "Tuller", deps: ["Bagnon"], loadOnDemand: true }),
    ua("Bagnon_Forever", { title: "Bagnon Forever", notes: "View the bags of your other characters", version: "1.7.6", author: "Tuller", deps: ["Bagnon"], savedVariables: ["BagnonForeverDB"] }),
    ua("DBM-Core", { title: "<DBM> Core", notes: "Deadly Boss Mods: warnings and timers for boss fights", version: "4.52", author: "Tandanu & Nitram", optionalDeps: ["DBM-GUI"], savedVariables: ["DBM_SavedOptions"], savedVariablesPerCharacter: ["DBM_UsedProfile"], dependents: ["DBM-GUI", "DBM-MC", "DBM-Party-Classic"] }),
    ua("DBM-GUI", { title: "<DBM> GUI", notes: "Options for Deadly Boss Mods", version: "4.52", author: "Tandanu & Nitram", deps: ["DBM-Core"], loadOnDemand: true }),
    ua("DBM-MC", { title: "<DBM> Molten Core", version: "4.52", deps: ["DBM-Core"], loadOnDemand: true }),
    ua("DBM-Party-Classic", { title: "<DBM> Party (Classic)", version: "4.52", deps: ["DBM-Core"], loadOnDemand: true }),
    ua("Gatherer", { notes: "Remembers where you found herbs, ore and treasure", version: "3.1.14", author: "Norganna", deps: ["LibSwag"], missingDeps: ["LibSwag"], savedVariables: ["GatherItems"] }),
    ua("MyBagsLayout", { title: "My Bags Layout", notes: "Personal bag layout", version: "2.1", interface: 20400, outdated: true }),
    ua("OldStuff", { hasToc: false, interface: null, outdated: true }),
    ua("OmniCC", { notes: "Cooldown count for everything", version: "3.1.4", author: "Tuller", savedVariables: ["OmniCC4Config"] }),
    ua("Questie", { notes: "Quest givers, objectives and turn-ins on your map", version: "9.4.1", managed: true, component: "addon.questie" }),
    ua("Recount", { notes: "Damage and healing meter", version: "4.0.2", author: "Elsia", optionalDeps: ["Ace3"], savedVariables: ["RecountDB"] }),
  ],
  characters: [
    { account: "THORGRIM", realm: ADDON_REALM, name: "Brannoc", key: `THORGRIM/${ADDON_REALM}/Brannoc`, hasFile: true, entries: { Recount: false, Gatherer: true } },
    { account: "THORGRIM", realm: ADDON_REALM, name: "Hildra", key: `THORGRIM/${ADDON_REALM}/Hildra`, hasFile: false, entries: {} },
    { account: "THORGRIM", realm: ADDON_REALM, name: "Thorgrim", key: `THORGRIM/${ADDON_REALM}/Thorgrim`, hasFile: true, entries: { "DBM-Core": true, "DBM-GUI": true, MyBagsLayout: false, Gatherer: false, Bagnon_Forever: false } },
  ],
};
