// Synthetic fixtures for the mock API. Names are made up for this project; no real player data.
const daysAgo = (d) => new Date(Date.now() - d * 864e5).toISOString();

export const fixtures = {
  accounts: {
    BBPLAYER: { id: 2, name: 'BBPLAYER', email: 'player@example.test', verified: true, createdAt: daysAgo(40), lastLogin: daysAgo(1), locked: false, banUntil: null, gm: false, rulesAcceptedVersion: '1', armoryVisibility: 'public', hiddenCharacters: [103], deleteAfter: null,
      devices: [{ id: 'dev-launcher-1', deviceName: 'Gaming PC', createdAt: daysAgo(20), lastSeenAt: daysAgo(1), ipPrefix: '192.168.1.0/24' }] },
    OLDRULES: { id: 3, name: 'OLDRULES', email: 'oldrules@example.test', verified: true, createdAt: daysAgo(90), lastLogin: daysAgo(30), locked: false, banUntil: null, gm: false, rulesAcceptedVersion: '0', armoryVisibility: 'public', hiddenCharacters: [], deleteAfter: null, devices: [] },
    SUSPENDED: { id: 4, name: 'SUSPENDED', email: 'suspended@example.test', verified: true, createdAt: daysAgo(60), lastLogin: daysAgo(5), locked: false, banUntil: '2026-12-31T00:00:00Z', gm: false, rulesAcceptedVersion: '1', armoryVisibility: 'public', hiddenCharacters: [], deleteAfter: null, devices: [] },
    SHYPLAYER: { id: 5, name: 'SHYPLAYER', email: 'shy@example.test', verified: true, createdAt: daysAgo(10), lastLogin: daysAgo(2), locked: false, banUntil: null, gm: false, rulesAcceptedVersion: '1', armoryVisibility: 'hidden', hiddenCharacters: [], deleteAfter: null, devices: [] },
    BBADMIN: { id: 1, name: 'BBADMIN', email: 'admin@example.test', verified: true, createdAt: daysAgo(100), lastLogin: daysAgo(0), locked: false, banUntil: null, gm: true, rulesAcceptedVersion: '1', armoryVisibility: 'public', hiddenCharacters: [], deleteAfter: null, devices: [] },
  },
  guilds: [
    { name: 'Ironhold Vanguard', createdAt: '2026-11-11T00:00:00Z' },
    { name: 'Emberforge Tinkers', createdAt: '2026-11-11T00:00:00Z' },
  ],
  characters: [
    { guid: 101, accountId: 2, name: 'Thorgrim', level: 60, race: 'Dwarf', class: 'Warrior', gender: 'Male', guild: 'Ironhold Vanguard', guildRank: 'Guild Master', online: true, lastSeen: 'today',
      equipment: [
        { slot: 'Head', itemId: 900001, name: 'Helm of the Deep Forge', quality: 4, itemLevel: 66 },
        { slot: 'Chest', itemId: 900002, name: 'Runebound Breastplate', quality: 3, itemLevel: 63 },
        { slot: 'Main hand', itemId: 900003, name: 'Anvilbreaker', quality: 5, itemLevel: 75 },
        { slot: 'Back', itemId: 900004, name: 'Tattered Wool Cloak', quality: 0, itemLevel: 5 },
        { slot: 'Feet', itemId: 900005, name: 'Sturdy Iron Boots', quality: 2, itemLevel: 45 },
        { slot: 'Shirt', itemId: 900006, name: 'Plain Linen Shirt', quality: 1, itemLevel: 1 },
      ],
      professions: [{ name: 'Mining', skill: 300, max: 300 }, { name: 'Blacksmithing', skill: 285, max: 300 }], achievementPoints: 1250, honorKills: 412, badges: ['Prestige'] },
    { guid: 102, accountId: 2, name: 'Elyndra', level: 42, race: 'Night Elf', class: 'Priest', gender: 'Female', guild: 'Ironhold Vanguard', guildRank: 'Officer', online: false, lastSeen: 'week',
      equipment: [{ slot: 'Head', itemId: 900010, name: 'Circlet of Quiet Stars', quality: 3, itemLevel: 44 }],
      professions: [{ name: 'Herbalism', skill: 210, max: 225 }], achievementPoints: 340, honorKills: 3, badges: [] },
    { guid: 103, accountId: 2, name: 'Secretalt', level: 12, race: 'Gnome', class: 'Mage', gender: 'Female', guild: 'Ironhold Vanguard', guildRank: 'Member', online: false, lastSeen: 'earlier', equipment: [], professions: [], achievementPoints: 0, honorKills: 0, badges: [] },
    { guid: 201, accountId: 3, name: 'Kaltrok', level: 25, race: 'Orc', class: 'Shaman', gender: 'Male', guild: 'Emberforge Tinkers', guildRank: 'Member', online: false, lastSeen: 'earlier', equipment: [], professions: [{ name: 'Skinning', skill: 120, max: 150 }], achievementPoints: 90, honorKills: 0, badges: ['Hardcore'] },
    { guid: 301, accountId: 5, name: 'Shadowmoss', level: 33, race: 'Undead', class: 'Rogue', gender: 'Male', guild: 'Ironhold Vanguard', guildRank: 'Member', online: false, lastSeen: 'today', equipment: [], professions: [], achievementPoints: 10, honorKills: 0, badges: [] },
    { guid: 401, accountId: 1, name: 'Gamemaster', level: 80, race: 'Human', class: 'Paladin', gender: 'Male', guild: 'Ironhold Vanguard', guildRank: 'Member', online: true, lastSeen: 'today', equipment: [], professions: [], achievementPoints: 0, honorKills: 0, badges: [] },
  ],
};
