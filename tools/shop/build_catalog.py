#!/usr/bin/env python3
"""P20.4 shop catalog generator (docs/systems/P20-shop-spec.md section 6.2).

Reads the server DataDir VanityCollection.dbc (the client's own catalog) and bb_world, applies the Bronzebeard filters and
the fail-closed power classes (spec 6.4), and writes a deterministic migration for the core:
    <core>/data/sql/updates/pending_db_world/rev_20261120_02_bb_p20_catalog.sql
plus a review TSV (every candidate with its decision and reason, gitignored, server/build/shop/catalog-review.tsv).

The committed SQL holds ids, prices, flags and item_template names only - never Ascension description text (spec 4.6).
Prices: server/conf/shop-prices.tsv (owner-editable defaults); per-row owner changes: server/conf/shop-overrides.tsv.

Run in WSL (python3 -I tools/shop/build_catalog.py [--dry-run]); the database password is read from the env file
(server/bronzebeard.env, DB_*), never from argv.
"""
import argparse, collections, csv, os, re, struct, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(REPO, 'tools', 'assets'))

# VanityCollection.dbc fields (core AscensionCompat.cpp:5189-5196, 6224-6229; docs/evidence/P9.2-items-mounts-vanity.txt)
F_ITEM, F_CATEGORY, F_DP, F_SP, F_BT, F_REALM0, F_FLAGS, F_CLASS_LO, F_CLASS_HI, F_RACE, F_DESC = 1, 2, 4, 5, 6, 7, 12, 13, 14, 15, 42
VANITY_FLAG_CANNOT_DELIVER, VANITY_FLAG_NOT_OFFERED = 0x4, 0x8
# Category mask bits, highest first (the client's VanityStore groups; scratch analysis p20-spec/vweb.py)
CATEGORY_BITS = [(0x40000000, 'Consumable'), (0x80000000, 'AzzarFaire'), (0x20000000, 'Seasonal'), (0x10000000, 'Toys'),
                 (0x8000000, 'Pets'), (0x4000000, 'Mounts'), (0x2000000, 'Convenience'), (0x1000000, 'TamedPets'),
                 (0x800000, 'Misc'), (0x400000, 'Spells'), (0x200000, 'Armor'), (0x100000, 'Weapons')]
# shop_category ids (rev_20261120_01_bb_p20_shop_schema.sql)
CATEGORY_ID = {'Toys': 6, 'Pets': 5, 'Mounts': 4, 'Convenience': 3, 'TamedPets': 12, 'Misc': 11, 'Spells': 10,
               'Armor': 8, 'Weapons': 9, 'services': 13, 'guild': 14, 'tomes': 15, 'tokens': 16, 'bundles': 17}
# core AscensionCompat.cpp:6585 (bank entitlements, handled by their own path) and :6592 (withheld mystic altars)
BANK_VANITY_ITEMS = {110000, 134985, 509892, 1180097}
MYSTIC_ALTAR_ITEMS = {406, 203954, 203955, 503515, 1903513, 2903513, 8210192, 8210195, 8210196, 8210197, 8210198,
                      8210199, 8210200, 8210201, 8210202, 8210203, 8210250}
WEBSTORE = re.compile(r'[Ww]eb ?[Ss](?:tore|hop)')
NA_BB = re.compile(r'Manastorm|Wildcard|Draft|Felforged|[Ss]easonal [Rr]ealm|Hero Class|Conquest of Azeroth|Wrath of the Lich King',)
BUNDLE = re.compile(r'(?:part of (?:the )?|from (?:the )?|on )"?((?:[A-Z0-9][\w\'’:/\- ]*?)?(?:Bundle(?: of [A-Z][\w\'’]+)?|Warchest|War Cache|Battle Cache|Coffer Bundle|Treasure Trove Bundle|Party Pack))')

# Bundle names (P20 renders v3, core rev_20261125_01_bb_p20_bundle_names.sql): "...from the Webstore as part of the X
# Bundle" matched the 'from the' alternative, so five names kept "Webstore as part of the"; "from the / The Archmage's
# Reliquary Bundle" split one bundle by its article. The SKUs generated then stay (orders, wishlists, art).
LEGACY_BUNDLE_SKU = {"Bundle of Ren'dorei": 'b-webstore-as-part-of-the-bundle',
                     'Gleaming Hoard of Unrelenting Justice Bundle': 'b-webstore-as-part-of-the-gleaming-hoard-of-un',
                     "Golden Gryphon Rider's Bundle": 'b-webstore-as-part-of-the-golden-gryphon-rider',
                     'Moonlit Hoard of Unrelenting Justice Bundle': 'b-webstore-as-part-of-the-moonlit-hoard-of-unr',
                     "Pearlescent Monarch's Treasure Trove Bundle": 'b-webstore-as-part-of-the-pearlescent-monarch-'}


def bundle_name(raw):
    name = raw.strip().strip('"')
    name = re.sub(r'^[Ww]eb ?[Ss](?:tore|hop) as part of (?:the )?', '', name)
    return re.sub(r'^[Tt]he (?=Archmage)', '', name)


# Evidenced non-vanity store items (spec 6.2 step 1, 1.2, 1.6). kind, category key, power class.
SERVICE_POTIONS = {200001: ('race', 'services'), 910200: ('faction', 'services'), 910201: ('customize', 'services'),
                   98485: ('guild_rename', 'guild')}
BT_BUNDLES = {778025: 25, 778024: 50, 777800: 100, 777801: 321, 778023: 500, 777802: 560, 778022: 1000, 778021: 2000,
              777805: 2800}
NAMED_ITEMS = [  # (exact item_template name, power class, category key)
    ('Book of Ascension', 'convenience', 'tomes'), ('Book of Artisans', 'convenience', 'tomes'),
    ("Craftsman's Codex", 'progression', 'tomes'), ('Battle Horn', 'convenience', 'Convenience'),
    ('Lootbot 3000', 'convenience', 'Convenience'), ('Wondrous Wisdomball', 'convenience', 'Convenience'),
    ('Warcraft Reborn Elite Warchest', 'progression', 'bundles'), ('Warcraft Reborn Master Warchest', 'progression', 'bundles'),
    ('Fel-Enchanted Warchest', 'progression', 'bundles'), ("Golden Gryphon Rider's Bundle", 'cosmetic', 'bundles'),
    ('Fuzzy Friends Bundle', 'cosmetic', 'bundles'), ('Flarendo the Furious', 'cosmetic', 'Mounts'),
    ('Reins of the Saprophyte Amalgam', 'cosmetic', 'Mounts'), ("Tradesman's Scroll", 'progression', 'tomes'),
    ('Guild Vault Voucher', 'convenience', 'guild'), ('Ornate Bank Voucher', 'convenience', 'Convenience'),
    ('Scroll of Unlearning', 'convenience', 'tomes'), ('Potion of Experience', 'progression', 'tomes'),
    ('Potion of Reputation', 'progression', 'tomes'),
]
NAMED_PREFIXES = [('Tome of Specialization', 'progression', 'tomes'), ('Riding Tome:', 'progression', 'tomes')]
UNRESOLVED_SLUGS = ['the-haunted-harvest-watcher-holiday-limited-time-exclusive (shop id 1133)', 'shop id 1134',
                    'shop id 1315']  # holiday exclusives: names not archived (spec 1.6)
NOT_OFFERED_NAMES = re.compile(r'Vanity Collection Sync|Scroll of Legacy|Character Transfer')
PROGRESSION_NAMES = re.compile(r'Warchest|War Cache|Battle Cache|Tome of Specialization|Potion of Experience|Riding Tome|Codex')
SERVICES = [('svc-rename', 'rename'), ('svc-customize', 'customize'), ('svc-race', 'race'), ('svc-faction', 'faction')]
SELLABLE = {'cosmetic', 'convenience', 'service', 'currency'}  # spec 6.4 (progression: P20-Q1 default, power: never)


def read_env(path):
    env = {}
    for line in open(path, encoding='utf-8'):
        m = re.match(r'^\s*([A-Z_][A-Z0-9_]*)=(.*)$', line)
        if m:
            env[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return env


def mysql(env, db, sql):
    proc = subprocess.run(['mysql', '-h' + env['DB_HOST'], '-P' + env['DB_PORT'], '-u' + env['DB_USER'], '--batch',
                           '--skip-column-names', '--raw', db, '-e', sql], capture_output=True, text=True,
                          env={**os.environ, 'MYSQL_PWD': env['DB_PASS']}, check=True)
    return [line.split('\t') for line in proc.stdout.splitlines() if line]


def read_dbc(path):
    data = open(path, 'rb').read()
    assert data[:4] == b'WDBC', path
    n, fields, size, ssize = struct.unpack_from('<4I', data, 4)
    strings = data[20 + n * size:]

    def text(offset):
        end = strings.find(b'\0', offset)
        return strings[offset:end].decode('utf-8', 'replace')
    for i in range(n):
        yield struct.unpack_from('<%dI' % fields, data, 20 + i * size), text


def category_of(mask):
    for bit, name in CATEGORY_BITS:
        if mask & bit:
            return name
    return 'none'


def stock_display_ids(client):
    """ItemDisplayInfo ids of the stock 3.3.5 client (enUS locale archives, never Ascension's patch-*.MPQ)."""
    import mpq_read
    ids = set()
    for rel in ['enUS/locale-enUS.MPQ', 'enUS/patch-enUS.MPQ', 'enUS/patch-enUS-2.MPQ', 'enUS/patch-enUS-3.MPQ']:
        path = os.path.join(client, 'Data', rel)
        if not os.path.exists(path):
            continue
        try:
            raw = mpq_read.MPQ(path).read('DBFilesClient\\ItemDisplayInfo.dbc')
        except KeyError:
            continue
        n, fields, size, _ = struct.unpack_from('<4I', raw, 4)
        ids |= {struct.unpack_from('<I', raw, 20 + i * size)[0] for i in range(n)}
    return ids


def load_prices(path):
    prices = {}
    for row in csv.reader(open(path, encoding='utf-8'), delimiter='\t'):
        if not row or row[0].startswith('#'):
            continue
        prices[row[0]] = int(row[1])
    return prices


def load_overrides(path):
    out = {}
    if not os.path.exists(path):
        return out
    for row in csv.reader(open(path, encoding='utf-8'), delimiter='\t'):
        if not row or row[0].startswith('#') or len(row) < 2:
            continue
        out[row[0]] = (row[1], row[2] if len(row) > 2 else '')
    return out


def sql_str(value):
    return "'" + str(value).replace('\\', '\\\\').replace("'", "''") + "'"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--env', default=os.path.join(REPO, 'server', 'bronzebeard.env'))
    ap.add_argument('--dbc', default=os.path.expanduser('~/bb-runtime/run/data/dbc/VanityCollection.dbc'))
    ap.add_argument('--client', default='/mnt/e/Bronzebeard/game/client')
    ap.add_argument('--core', default=os.path.expanduser('~/bb-runtime/wt/p20-core'))
    ap.add_argument('--prices', default=os.path.join(REPO, 'server', 'conf', 'shop-prices.tsv'))
    ap.add_argument('--packs', default=os.path.join(REPO, 'server', 'conf', 'shop-packs.tsv'))
    ap.add_argument('--promos', default=os.path.join(REPO, 'server', 'conf', 'shop-promos.tsv'))
    ap.add_argument('--overrides', default=os.path.join(REPO, 'server', 'conf', 'shop-overrides.tsv'))
    ap.add_argument('--review', default=os.path.join(REPO, 'server', 'build', 'shop', 'catalog-review.tsv'))
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    env = read_env(args.env)
    world = env.get('DB_WORLD', 'bb_world')
    prices = load_prices(args.prices)
    overrides = load_overrides(args.overrides)
    stock = stock_display_ids(args.client)

    items = {}
    cols = ('entry,REPLACE(REPLACE(REPLACE(name,CHAR(9)," "),CHAR(10)," "),CHAR(13),""),class,subclass,Quality,displayid,ScalingStatDistribution,'
            'stat_value1<>0 OR stat_value2<>0 OR stat_value3<>0 OR stat_value4<>0 OR stat_value5<>0 OR stat_value6<>0 '
            'OR stat_value7<>0 OR stat_value8<>0 OR stat_value9<>0 OR stat_value10<>0,'
            '(spelltrigger_1=1 AND spellid_1>0) OR (spelltrigger_2=1 AND spellid_2>0) OR (spelltrigger_3=1 AND spellid_3>0),'
            'AllowableClass')
    for row in mysql(env, world, f'SELECT {cols} FROM item_template'):
        items[int(row[0])] = {'name': row[1], 'class': int(row[2]), 'subclass': int(row[3]), 'quality': int(row[4]),
                              'display': int(row[5]), 'scaling': int(row[6]), 'stats': row[7] == '1',
                              'equip_spell': row[8] == '1', 'classes': int(row[9])}
    by_name = collections.defaultdict(list)
    for entry, item in items.items():
        by_name[item['name']].append(entry)

    offers, review, bundles = {}, [], collections.defaultdict(list)
    vanity_ids = set()

    def origin(entry):
        return 'blizzard-model' if items[entry]['display'] in stock else 'ascension-custom'

    def power_of(entry, base):
        it = items[entry]
        if it['stats'] or it['scaling'] or it['equip_spell'] or it['quality'] == 7:
            return 'power'
        return base

    def decide(sku, offer, reason=''):
        action = overrides.get(sku)
        if action and action[0] == 'exclude':
            review.append((sku, offer.get('item_id') or '', offer['kind'], offer['power_class'], 'excluded', 'override'))
            return
        if action and action[0] == 'price':
            offer['price_dp'] = int(action[1])
            offer['evidence'] = 'owner:shop-overrides.tsv'
        if offer['power_class'] not in SELLABLE and not (action and action[0] == 'include'):
            review.append((sku, offer.get('item_id') or '', offer['kind'], offer['power_class'], 'dropped',
                           reason or f"power class {offer['power_class']} is not sold for DP (spec 6.4, P20-Q1)"))
            return
        offers[sku] = offer
        review.append((sku, offer.get('item_id') or '', offer['kind'], offer['power_class'], 'offered', offer['evidence']))

    # 1. VanityCollection rows the client marks "Webstore"
    for v, text in read_dbc(args.dbc):
        entry = v[F_ITEM]
        if entry:
            vanity_ids.add(entry)
        desc = text(v[F_DESC]).strip()
        if not entry or not WEBSTORE.search(desc):
            continue
        cat = category_of(v[F_CATEGORY])
        sku = f'v-{entry}'
        why = None
        if entry not in items:
            why = 'no item_template row'
        elif not v[F_REALM0]:
            why = 'live realm flag 0'
        elif v[F_FLAGS] & VANITY_FLAG_NOT_OFFERED:
            why = 'VANITY_FLAG_NOT_OFFERED'
        elif (v[F_CLASS_LO] or v[F_CLASS_HI]) and not (v[F_CLASS_LO] & 0x5DF):
            why = 'class mask without any of the nine Bronzebeard classes (hero/CoA/DK-only)'
        elif NA_BB.search(desc) or NA_BB.search(items[entry]['name']):
            why = 'tied to a system that is N/A on Bronzebeard (D-020/D-037)'
        elif entry in MYSTIC_ALTAR_ITEMS:
            why = 'withheld (IsWithheldVanityItem: no Mystic Enchanting altars on this realm)'
        elif entry in BANK_VANITY_ITEMS:
            why = 'bank entitlement (own unlock path; not a collection offer)'
        elif cat in ('Seasonal', 'AzzarFaire', 'none'):
            why = f'category {cat} is not a webstore category on Bronzebeard'
        elif NOT_OFFERED_NAMES.search(items[entry]['name']):
            why = 'realm-bound live service, not offered on a single realm (OWNER-DECISIONS P20-Q3)'
        if why:
            review.append((sku, entry, 'vanity', '', 'dropped', why))
            continue
        consumable = cat == 'Consumable'
        base = 'progression' if PROGRESSION_NAMES.search(items[entry]['name']) else (
            'convenience' if cat == 'Convenience' else 'cosmetic')
        flags = ['refund_ok', 'gift_ok'] + ([] if consumable else ['account_unlock'])
        if not consumable and not v[F_FLAGS] & VANITY_FLAG_CANNOT_DELIVER:
            flags.append('deliver_to_bags')
        m = BUNDLE.search(desc)
        evidence = 'dbc:webstore' + (' (bundle line)' if m else '')
        price_key = 'vanity-' + cat.lower()
        offer = {'kind': 'item' if consumable else 'vanity', 'category_id': CATEGORY_ID.get(cat, 3),
                 'name': items[entry]['name'], 'item_id': entry, 'item_count': 1, 'service': None,
                 'power_class': power_of(entry, base), 'origin': origin(entry), 'price_dp': prices.get(price_key),
                 'price_bt': v[F_BT] or None, 'flags': flags, 'evidence': evidence + '; price default:' + price_key}
        decide(sku, offer, 'item carries stats, scaling, an equip spell or is an heirloom (fail closed, spec 6.4)'
               if offer['power_class'] == 'power' else '')
        if m and sku in offers:
            bundles[bundle_name(m.group(1))].append(sku)

    # 2. service potions, Bazaar Token bundles, named store items
    for entry, (service, cat) in sorted(SERVICE_POTIONS.items()):
        if entry not in items:
            review.append((f'i-{entry}', entry, 'item', 'service', 'dropped', 'no item_template row'))
            continue
        decide(f'i-{entry}', {'kind': 'item', 'category_id': CATEGORY_ID[cat], 'name': items[entry]['name'],
                              'item_id': entry, 'item_count': 1, 'service': None, 'power_class': 'service',
                              'origin': 'ascension-custom', 'price_dp': prices.get('potion-' + service),
                              'price_bt': None, 'flags': ['refund_ok', 'gift_ok'],
                              'evidence': 'live:item (spec 1.2); price default:potion-' + service})
    for entry, tokens in sorted(BT_BUNDLES.items()):
        if entry not in items:
            review.append((f'i-{entry}', entry, 'item', 'currency', 'dropped', 'no item_template row'))
            continue
        per100 = prices.get('bazaar-tokens-per-100')
        decide(f'i-{entry}', {'kind': 'item', 'category_id': CATEGORY_ID['tokens'], 'name': items[entry]['name'],
                              'item_id': entry, 'item_count': 1, 'service': None, 'power_class': 'currency',
                              'origin': 'ascension-custom', 'price_dp': max(1, round(tokens * per100 / 100)) if per100 else None,
                              'price_bt': None, 'flags': ['refund_ok'],
                              'evidence': f'live:wcr-itemcache ({tokens} tokens, spec 1.1); price default:bazaar-tokens-per-100'})
    named = [(n, pc, cat, by_name.get(n, [])) for n, pc, cat in NAMED_ITEMS]
    for prefix, pc, cat in NAMED_PREFIXES:
        for name in sorted(by_name):
            if name.startswith(prefix):
                named.append((name, pc, cat, by_name[name]))
    for name, pc, cat, entries in named:
        if not entries:
            review.append(('?', '', 'item', pc, 'unresolved', f'no item_template row named "{name}"'))
            continue
        pick = sorted(entries, key=lambda e: (e not in vanity_ids, e))[0]
        sku = f'v-{pick}' if pick in vanity_ids and f'v-{pick}' in offers else f'i-{pick}'
        if sku in offers:
            continue
        if len(entries) > 1:
            review.append((sku, pick, 'item', pc, 'note', f'"{name}" has {len(entries)} entries {sorted(entries)}; picked {pick}'))
        decide(sku, {'kind': 'item', 'category_id': CATEGORY_ID.get(cat, 3), 'name': name, 'item_id': pick,
                     'item_count': 1, 'service': None, 'power_class': power_of(pick, pc), 'origin': origin(pick),
                     'price_dp': prices.get('item-' + pc), 'price_bt': None, 'flags': ['refund_ok'],
                     'evidence': 'live:store-item (spec 1.6); price default:item-' + pc})
    for slug in UNRESOLVED_SLUGS:
        review.append(('?', '', 'item', '', 'unresolved', f'{slug}: item name not archived'))

    # 3. character services applied directly (spec 6.1, OWNER-DECISIONS P20-Q7)
    for sku, service in SERVICES:
        decide(sku, {'kind': 'service', 'category_id': CATEGORY_ID['services'], 'name': {
            'rename': 'Character Rename', 'customize': 'Character Customization', 'race': 'Race Change',
            'faction': 'Faction Change'}[service], 'item_id': None, 'item_count': 1, 'service': service,
            'power_class': 'service', 'origin': 'bronzebeard', 'price_dp': prices.get('service-' + service),
            'price_bt': None, 'flags': ['refund_ok'], 'evidence': 'live:services (spec 1.6); price default:service-' + service})

    # 4. bundles named in the descriptions: lines = the offered rows naming them (spec 6.2 step 1, 6.5)
    pct = prices.get('bundle-percent-of-lines', 100)
    bundle_lines = {}
    for name, skus in sorted(bundles.items()):
        if len(skus) < 2:
            continue
        slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:44]
        sku = LEGACY_BUNDLE_SKU.get(name, f'b-{slug}')
        total = sum(offers[s]['price_dp'] or 0 for s in skus)
        decide(sku, {'kind': 'bundle', 'category_id': CATEGORY_ID['bundles'], 'name': name, 'item_id': None,
                     'item_count': 1, 'service': None, 'power_class': 'cosmetic', 'origin': 'ascension-custom',
                     'price_dp': max(1, total * pct // 100), 'price_bt': None, 'flags': ['gift_ok'],
                     'evidence': f'dbc:webstore bundle ({len(skus)} lines); price default:bundle-percent-of-lines'})
        if sku in offers:
            bundle_lines[sku] = sorted(skus)

    for sku, offer in offers.items():
        if offer['price_dp'] is None:
            offer['flags'].append('hidden')
            offer['evidence'] += ' (no default price: hidden)'

    counts = collections.Counter((o['kind'], o['category_id']) for o in offers.values())
    power = sum(1 for o in offers.values() if o['power_class'] == 'power')
    print(f'offers {len(offers)} (power {power}), bundles {len(bundle_lines)}, review rows {len(review)}')
    for (kind, cat), n in sorted(counts.items()):
        print(f'  {kind:8} category {cat:3} {n}')
    decisions = collections.Counter((r[4], r[5].split(' (')[0] if r[4] == 'dropped' else '') for r in review)
    for (decision, why), n in sorted(decisions.items()):
        if decision != 'offered':
            print(f'  {decision:10} {n:5} {why}')
    assert power == 0, 'power offers in the sellable set'
    if args.dry_run:
        return

    os.makedirs(os.path.dirname(args.review), exist_ok=True)
    with open(args.review, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('sku\titem\tkind\tpower_class\tdecision\treason\n')
        for row in sorted(review, key=lambda r: (r[4], str(r[0]))):
            fh.write('\t'.join(str(c) for c in row) + '\n')

    out = os.path.join(args.core, 'data', 'sql', 'updates', 'pending_db_world', 'rev_20261120_02_bb_p20_catalog.sql')
    lines = ['-- Bronzebeard P20 shop catalog, generated by tools/shop/build_catalog.py (Bronzebeard repo); do not edit by hand.',
             '-- Source: the client VanityCollection.dbc rows marked "Webstore" + the evidenced store items (spec 6.2),',
             f'-- filtered for Bronzebeard; {len(offers)} offers, {len(bundle_lines)} bundles, 0 power offers. Names are item_template',
             '-- names; no Ascension description text. Prices: server/conf/shop-prices.tsv defaults unless the evidence says live.',
             "DELETE FROM `shop_bundle_line` WHERE `bundle_sku` LIKE 'b-%';",
             "DELETE FROM `shop_offer` WHERE `sku` LIKE 'v-%' OR `sku` LIKE 'i-%' OR `sku` LIKE 'svc-%' OR `sku` LIKE 'b-%';"]
    columns = ('`sku`, `kind`, `category_id`, `name`, `item_id`, `item_count`, `service`, `power_class`, `origin`, '
               '`price_dp`, `price_vp`, `price_bt`, `flags`, `evidence`, `sort`')
    rows, skus = [], []
    for sort, sku in enumerate(sorted(offers, key=lambda s: (offers[s]['category_id'], offers[s]['name'], s))):
        o = offers[sku]
        skus.append(sku)
        rows.append('(' + ', '.join([sql_str(sku), sql_str(o['kind']), str(o['category_id']), sql_str(o['name'][:96]),
                                     str(o['item_id']) if o['item_id'] else 'NULL', str(o['item_count']),
                                     sql_str(o['service']) if o['service'] else 'NULL', sql_str(o['power_class']),
                                     sql_str(o['origin']), str(o['price_dp']) if o['price_dp'] is not None else 'NULL',
                                     'NULL', str(o['price_bt']) if o['price_bt'] else 'NULL',
                                     sql_str(','.join(sorted(set(o['flags'])))), sql_str(o['evidence']),
                                     str(sort * 10)]) + ')')
    for start in range(0, len(rows), 200):
        chunk = skus[start:start + 200]
        lines.append('DELETE FROM `shop_offer` WHERE `sku` IN (' + ', '.join(sql_str(s) for s in chunk) + ');')
        lines.append(f'INSERT INTO `shop_offer` ({columns}) VALUES')
        lines.append(',\n'.join(rows[start:start + 200]) + ';')
    blines = [f'({sql_str(b)}, {sql_str(s)})' for b in sorted(bundle_lines) for s in bundle_lines[b]]
    if blines:
        lines.append('DELETE FROM `shop_bundle_line` WHERE `bundle_sku` IN (' + ', '.join(sql_str(b) for b in sorted(bundle_lines)) + ');')
        lines.append('INSERT INTO `shop_bundle_line` (`bundle_sku`, `line_sku`) VALUES')
        lines.append(',\n'.join(blines) + ';')
    packs = [r for r in csv.reader(open(args.packs, encoding='utf-8'), delimiter='\t') if r and not r[0].startswith('#')]
    promos = [r for r in csv.reader(open(args.promos, encoding='utf-8'), delimiter='\t') if r and not r[0].startswith('#')]
    lines.append('-- Point packs and promotions: server/conf/shop-packs.tsv and shop-promos.tsv (promotions all disabled, spec 13.6).')
    lines.append('DELETE FROM `shop_pack` WHERE `sku` IN (' + ', '.join(sql_str(r[0]) for r in packs) + ');')
    lines.append('INSERT INTO `shop_pack` (`id`, `sku`, `dp`, `bonus_dp`, `price_minor`, `currency`, `enabled`, `evidence`) VALUES')
    lines.append(',\n'.join(f'({n}, {sql_str(r[0])}, {int(r[1])}, {int(r[2])}, {int(r[3])}, {sql_str(r[4])}, {int(r[5])}, '
                            f'{sql_str(r[6])})' for n, r in enumerate(packs, 1)) + ';')
    lines.append('DELETE FROM `shop_promo` WHERE `id` IN (' + ', '.join(str(int(r[0])) for r in promos) + ');')
    lines.append('INSERT INTO `shop_promo` (`id`, `kind`, `value`, `gift_sku`, `threshold_minor`, `enabled`, `label`, `evidence`) VALUES')
    lines.append(',\n'.join(f'({int(r[0])}, {sql_str(r[1])}, {int(r[2])}, {sql_str(r[3]) if r[3] else "NULL"}, '
                            f'{int(r[4]) if r[1] == "threshold_gift" else "NULL"}, 0, {sql_str(r[6])}, {sql_str(r[7])})'
                            for r in promos) + ';')
    with open(out, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(lines) + '\n')
    print('wrote', out)
    print('wrote', args.review)


if __name__ == '__main__':
    main()
