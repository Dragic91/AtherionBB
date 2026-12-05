"""overlay_70961.py - the transmog set pieces retail added after 12.1.0.69933 (the build Eclipse's bb line plans from), from the
owner's local 12.1.5.70961 install, so the normal bb pipeline can port them.

  python -I overlay_70961.py <inventory.json> [--apply]      rows + the files the rows name
  python -I overlay_70961.py --fetch-plans                   every id of work\\bb\\fetch_plan*.json not cached yet (an m2's skins,
                                                             anims, textures midnight_plan --deps found), from the local install

A FileDataID names one file for life, so the new rows' files join the 69933 art cache as Eclipse's retail_fetch.fetch_at does for
races_spec.OVERLAY_BUILDS; rows are APPENDED to the 69933 CSVs only where the table has no row with that key (backups:
D:\\atherion-work\\wardrobe-sets\\backup-pre\\db2-69933\\). The rows: the new appearances (every appearance of a visible retail set
the 69933 tables lack), their ItemModifiedAppearance / Item / ItemSparse rows, their displays and everything a display names
(ItemDisplayInfoMaterialRes, ItemDisplayInfoModelMatRes, ModelFileData, TextureFileData, ComponentModel/TextureFileData,
HelmetGeosetData), TransmogSet / TransmogSetItem rows of the sets."""
import csv
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.join(os.path.dirname(HERE), 'retail-pipeline', 'tools')
ECL = r'E:\Bronzebeard\external\Eclipse-DEV'
DB2 = os.path.join(ECL, 're', 'out', 'races', 'db2-12.1.0.69933')
BACKUP = os.path.join(os.environ.get('WARDROBE_SETS_OUT', r'D:\atherion-work\wardrobe-sets'), 'backup-pre', 'db2-69933')
LISTFILE = r'D:\atherion-work\retail\community-listfile.csv'
TABLES = ('ItemAppearance', 'ItemModifiedAppearance', 'Item', 'ItemSparse', 'ItemDisplayInfo', 'ItemDisplayInfoMaterialRes',
          'ItemDisplayInfoModelMatRes', 'ModelFileData', 'TextureFileData', 'ComponentModelFileData', 'ComponentTextureFileData',
          'HelmetGeosetData', 'TransmogSet', 'TransmogSetItem')
KEY = {'ModelFileData': 'FileDataID', 'TextureFileData': 'FileDataID'}


def retail():
    os.environ.setdefault('ATHERION_LOCAL_CASC', 'wow')
    sys.path.insert(0, PIPE)
    import retail_db2
    return retail_db2.Tables()


def eclipse_fetch():
    os.environ.setdefault('ECLIPSE_LINE', 'bb')
    for p in (r'\tools\midnight', r'\tools\lib', r'\tools', r'\tools\races'):
        sys.path.insert(0, ECL + p)
    import retail_fetch as RF
    return RF


def listfile_names(ids):
    want = {str(i) for i in ids}
    out = {}
    with open(LISTFILE, encoding='utf-8', errors='replace') as f:
        for line in f:
            k, _, v = line.rstrip('\n').partition(';')
            if k in want:
                out[int(k)] = v.split('/')[-1]
    return out


def local_fetch(ids):
    """ids -> Eclipse's 69933 art cache, read from the local 70961 install (content key checked by retail_cdn)"""
    sys.path.insert(0, PIPE)
    os.environ.setdefault('ATHERION_LOCAL_CASC', 'wow')
    import retail_cdn
    RF = eclipse_fetch()
    todo = sorted({int(i) for i in ids if int(i) > 0 and not RF.have(int(i))})
    if not todo:
        print('local fetch: nothing to do'); return
    fails = retail_cdn.fetch(todo)
    names = listfile_names(todo)
    got = 0
    for i in todo:
        if i in fails or not os.path.exists(retail_cdn.path(i)):
            continue
        os.makedirs(RF.ART, exist_ok=True)
        shutil.copyfile(retail_cdn.path(i), RF.path_of(i))
        if i in names:
            RF.names()[str(i)] = names[i]
        got += 1
    RF._save_names()
    print('local fetch: %d wanted, %d copied into %s, %d failed %s' % (len(todo), got, RF.ART, len(fails),
                                                                    sorted(fails.items())[:5]))


def flat(row, header):
    out = []
    for h in header:
        base, _, idx = h.rpartition('_')
        if h in row:
            v = row[h]
        elif base in row and idx.isdigit() and isinstance(row[base], (list, tuple)):
            v = row[base][int(idx)] if int(idx) < len(row[base]) else 0
        else:
            v = ''
        if isinstance(v, float):
            v = repr(v)
        out.append(v)
    return out


def main():
    if '--fetch-plans' in sys.argv:
        ids = set()
        for n in ('fetch_plan.json', 'fetch_plan2.json'):
            p = os.path.join(ECL, 'work', 'bb', n)
            if os.path.exists(p):
                d = json.load(open(p, encoding='utf-8'))

                def walk(x):
                    if isinstance(x, dict):
                        for k, v in x.items():
                            if str(k).isdigit():
                                ids.add(int(k))
                            walk(v)
                    elif isinstance(x, list):
                        for v in x:
                            if isinstance(v, int):
                                ids.add(v)
                            else:
                                walk(v)
                walk(d)
        local_fetch(ids)
        return
    inv = json.load(open(sys.argv[1]))
    apply = '--apply' in sys.argv
    old_ia = {r['ID'] for r in csv.DictReader(open(os.path.join(DB2, 'ItemAppearance.csv'), encoding='utf-8', newline=''))}
    new_ia, sets = set(), set()
    for s in inv['sets'].values():
        if s['retail_ima_lost']:
            continue
        for p in s['pieces']:
            if str(p['a']) not in old_ia:
                new_ia.add(p['a']); sets.add(s['id'])
    t = retail()
    ia = {r['ID']: r for r in t['ItemAppearance'] if r['ID'] in new_ia}
    disp = {r['ItemAppearance'] if False else r['ItemDisplayInfoID'] for r in ia.values()}
    ima = [r for r in t['ItemModifiedAppearance'] if r['ItemAppearanceID'] in new_ia]
    items = {r['ItemID'] for r in ima}
    idi = {r['ID']: r for r in t['ItemDisplayInfo'] if r['ID'] in disp}
    matres = [r for r in t['ItemDisplayInfoMaterialRes'] if r['ItemDisplayInfoID'] in disp]
    modres = [r for r in t['ItemDisplayInfoModelMatRes'] if r['ItemDisplayInfoID'] in disp]
    model_res = {x for r in idi.values() for x in r['ModelResourcesID'] if x}
    mat_res = {x for r in idi.values() for x in r['ModelMaterialResourcesID'] if x} | \
              {r['MaterialResourcesID'] for r in matres + modres}
    mfd = [r for r in t['ModelFileData'] if r['ModelResourcesID'] in model_res]
    tfd = [r for r in t['TextureFileData'] if r['MaterialResourcesID'] in mat_res]
    fd = {r['FileDataID'] for r in mfd + tfd}
    vis = {x for r in idi.values() for x in r['HelmetGeosetVis'] if x}
    want = {
        'ItemAppearance': list(ia.values()), 'ItemModifiedAppearance': ima,
        'Item': [r for r in t['Item'] if r['ID'] in items], 'ItemSparse': [r for r in t['ItemSparse'] if r['ID'] in items],
        'ItemDisplayInfo': list(idi.values()), 'ItemDisplayInfoMaterialRes': matres, 'ItemDisplayInfoModelMatRes': modres,
        'ModelFileData': mfd, 'TextureFileData': tfd,
        'ComponentModelFileData': [r for r in t['ComponentModelFileData'] if r['ID'] in fd],
        'ComponentTextureFileData': [r for r in t['ComponentTextureFileData'] if r['ID'] in fd],
        'HelmetGeosetData': [r for r in t['HelmetGeosetData'] if r['HelmetGeosetVisDataID'] in vis],
        'TransmogSet': [r for r in t['TransmogSet'] if r['ID'] in sets],
        'TransmogSetItem': [r for r in t['TransmogSetItem'] if r['TransmogSetID'] in sets],
    }
    print('new appearances', len(new_ia), 'in', len(sets), 'sets; displays', len(idi), '; files', len(fd))
    os.makedirs(BACKUP, exist_ok=True)
    for name in TABLES:
        path = os.path.join(DB2, name + '.csv')
        with open(path, encoding='utf-8', newline='') as f:
            rd = csv.reader(f)
            header = next(rd)
            k = header.index(KEY.get(name, 'ID'))
            have = {r[k] for r in rd}
        add = [flat(r, header) for r in want[name]]
        add = [r for r in add if str(r[k]) not in have]
        print('  %-28s +%d rows' % (name, len(add)))
        if apply and add:
            if not os.path.exists(os.path.join(BACKUP, name + '.csv')):
                shutil.copyfile(path, os.path.join(BACKUP, name + '.csv'))
            with open(path, 'a', encoding='utf-8', newline='') as f:
                csv.writer(f, lineterminator='\n').writerows(add)
    icons = {r['DefaultIconFileDataID'] for r in ia.values() if r.get('DefaultIconFileDataID')}
    if apply:
        local_fetch(fd | icons)


if __name__ == '__main__':
    main()
