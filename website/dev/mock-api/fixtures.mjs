// Synthetic fixtures for the mock API. Names are made up for this project; no real player data.
// displayId/enchantId/appearance are synthetic too (Thorgrim's match bb-api's dev fixtures).
const daysAgo = (d) => new Date(Date.now() - d * 864e5).toISOString();

export const fixtures = {
  accounts: {
    BBPLAYER: { id: 2, name: 'BBPLAYER', email: 'player@example.test', verified: true, createdAt: daysAgo(40), lastLogin: daysAgo(1), locked: false, banUntil: null, gm: false, rulesAcceptedVersion: '1', armoryVisibility: 'public', hiddenCharacters: [103], deleteAfter: null,
      devices: [{ id: 'dev-launcher-1', deviceName: 'Gaming PC', createdAt: daysAgo(20), lastSeenAt: daysAgo(1), ipPrefix: '192.168.1.0/24' }] },
    OLDRULES: { id: 3, name: 'OLDRULES', email: 'oldrules@example.test', verified: true, createdAt: daysAgo(90), lastLogin: daysAgo(30), locked: false, banUntil: null, gm: false, rulesAcceptedVersion: '0', armoryVisibility: 'public', hiddenCharacters: [], deleteAfter: null, devices: [] },
    SUSPENDED: { id: 4, name: 'SUSPENDED', email: 'suspended@example.test', verified: true, createdAt: daysAgo(60), lastLogin: daysAgo(5), locked: false, banUntil: '2026-12-31T00:00:00Z', gm: false, rulesAcceptedVersion: '1', armoryVisibility: 'public', hiddenCharacters: [], deleteAfter: null, devices: [] },
    SHYPLAYER: { id: 5, name: 'SHYPLAYER', email: 'shy@example.test', verified: true, createdAt: daysAgo(10), lastLogin: daysAgo(2), locked: false, banUntil: null, gm: false, rulesAcceptedVersion: '1', armoryVisibility: 'hidden', hiddenCharacters: [], deleteAfter: null, devices: [] },
    // 2FA on, fixed secret so tests can compute codes (RFC 6238); recovery codes are single use.
    BBTOTP: { id: 6, name: 'BBTOTP', email: 'totp@example.test', verified: true, createdAt: daysAgo(30), lastLogin: daysAgo(3), locked: false, banUntil: null, gm: false, rulesAcceptedVersion: '1', armoryVisibility: 'public', hiddenCharacters: [], deleteAfter: null, devices: [],
      twoFactor: { enabled: true, enabledAt: daysAgo(30), secret: 'JBSWY3DPEHPK3PXP', recoveryCodes: ['TOTPA-AAAA2', 'TOTPB-BBBB3', 'TOTPC-CCCC4', 'TOTPD-DDDD5', 'TOTPE-EEEE6', 'TOTPF-FFFF7', 'TOTPG-GGGG2', 'TOTPH-HHHH3', 'TOTPJ-JJJJ4', 'TOTPK-KKKK5'] } },
    BBADMIN: { id: 1, name: 'BBADMIN', email: 'admin@example.test', verified: true, createdAt: daysAgo(100), lastLogin: daysAgo(0), locked: false, banUntil: null, gm: true, rulesAcceptedVersion: '1', armoryVisibility: 'public', hiddenCharacters: [], deleteAfter: null, devices: [] },
  },
  guilds: [
    { name: 'Ironhold Vanguard', createdAt: '2026-11-11T00:00:00Z' },
    { name: 'Emberforge Tinkers', createdAt: '2026-11-11T00:00:00Z' },
  ],
  characters: [
    { guid: 101, accountId: 2, name: 'Thorgrim', appearance: { skin: 3, face: 5, hairStyle: 7, hairColor: 2, facialStyle: 4 }, level: 60, race: 'Dwarf', class: 'Warrior', gender: 'Male', guild: 'Ironhold Vanguard', guildRank: 'Guild Master', online: true, lastSeen: 'today',
      equipment: [
        { slot: 'Head', itemId: 900001, name: 'Helm of the Deep Forge', quality: 4, itemLevel: 66, displayId: 41250, enchantId: 3819 },
        { slot: 'Chest', itemId: 900002, name: 'Runebound Breastplate', quality: 3, itemLevel: 63, displayId: 41255, enchantId: 0 },
        { slot: 'Main hand', itemId: 900003, name: 'Anvilbreaker', quality: 5, itemLevel: 75, displayId: 41262, enchantId: 0 },
        { slot: 'Back', itemId: 900004, name: 'Tattered Wool Cloak', quality: 0, itemLevel: 5, displayId: 41270, enchantId: 0 },
        { slot: 'Feet', itemId: 900005, name: 'Sturdy Iron Boots', quality: 2, itemLevel: 45, displayId: 41281, enchantId: 0 },
        { slot: 'Shirt', itemId: 900006, name: 'Plain Linen Shirt', quality: 1, itemLevel: 1, displayId: 41290, enchantId: 0 },
      ],
      professions: [{ name: 'Mining', skill: 300, max: 300 }, { name: 'Blacksmithing', skill: 285, max: 300 }], achievementPoints: 1250, honorKills: 412, badges: ['Prestige'] },
    { guid: 102, accountId: 2, name: 'Elyndra', appearance: { skin: 2, face: 4, hairStyle: 1, hairColor: 3, facialStyle: 0 }, level: 42, race: 'Night Elf', class: 'Priest', gender: 'Female', guild: 'Ironhold Vanguard', guildRank: 'Officer', online: false, lastSeen: 'week',
      equipment: [{ slot: 'Head', itemId: 900010, name: 'Circlet of Quiet Stars', quality: 3, itemLevel: 44, displayId: 41302, enchantId: 0 }],
      professions: [{ name: 'Herbalism', skill: 210, max: 225 }], achievementPoints: 340, honorKills: 3, badges: [] },
    { guid: 103, accountId: 2, name: 'Secretalt', appearance: { skin: 1, face: 2, hairStyle: 3, hairColor: 4, facialStyle: 1 }, level: 12, race: 'Gnome', class: 'Mage', gender: 'Female', guild: 'Ironhold Vanguard', guildRank: 'Member', online: false, lastSeen: 'earlier', equipment: [], professions: [], achievementPoints: 0, honorKills: 0, badges: [] },
    { guid: 201, accountId: 3, name: 'Kaltrok', appearance: { skin: 4, face: 1, hairStyle: 2, hairColor: 0, facialStyle: 3 }, level: 25, race: 'Orc', class: 'Shaman', gender: 'Male', guild: 'Emberforge Tinkers', guildRank: 'Member', online: false, lastSeen: 'earlier', equipment: [], professions: [{ name: 'Skinning', skill: 120, max: 150 }], achievementPoints: 90, honorKills: 0, badges: ['Hardcore'] },
    { guid: 301, accountId: 5, name: 'Shadowmoss', appearance: { skin: 2, face: 3, hairStyle: 4, hairColor: 5, facialStyle: 1 }, level: 33, race: 'Undead', class: 'Rogue', gender: 'Male', guild: 'Ironhold Vanguard', guildRank: 'Member', online: false, lastSeen: 'today', equipment: [], professions: [], achievementPoints: 10, honorKills: 0, badges: [] },
    { guid: 401, accountId: 1, name: 'Gamemaster', appearance: { skin: 0, face: 0, hairStyle: 0, hairColor: 0, facialStyle: 0 }, level: 80, race: 'Human', class: 'Paladin', gender: 'Male', guild: 'Ironhold Vanguard', guildRank: 'Member', online: true, lastSeen: 'today', equipment: [], professions: [], achievementPoints: 0, honorKills: 0, badges: [] },
  ],
};
