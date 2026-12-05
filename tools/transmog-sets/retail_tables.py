"""retail_tables.py - the retail tables the wardrobe-sets tools read, from the owner's local retail install.

  python -I retail_tables.py            refresh the cache (D:\\atherion-work\\wardrobe-sets\\cache\\retail_<build>.pkl)

  from retail_tables import load; t = load()   # dict name -> list of row dicts, t['_build'] = the build string

Reads through tools/retail-pipeline/tools/retail_db2.py with ATHERION_LOCAL_CASC=wow (the pinned build of
tools/retail-pipeline/retail/build.ini, 12.1.5.70961 on 2026-12-04). Only the tables the set tools need are kept."""
import os
import pickle
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.join(os.path.dirname(HERE), 'retail-pipeline', 'tools')
OUT = os.environ.get('WARDROBE_SETS_OUT', r'D:\atherion-work\wardrobe-sets')
CACHE = os.path.join(OUT, 'cache')
TABLES = ('TransmogSet', 'TransmogSetItem', 'TransmogSetGroup', 'ItemModifiedAppearance', 'ItemAppearance', 'Item',
          'ItemSparse', 'PlayerCondition', 'ChrRaces', 'ChrClasses', 'ItemDisplayInfo', 'ItemNameDescription')
KEEP_SPARSE = ('ID', 'Display_lang', 'OverallQualityID', 'InventoryType', 'AllowableClass', 'AllowableRace')


def build_version():
    ini = os.path.join(os.path.dirname(PIPE), 'retail', 'build.ini')
    for line in open(ini, encoding='utf-8'):
        if line.startswith('version='):
            return line.strip().split('=', 1)[1]
    raise SystemExit('no version in ' + ini)


def refresh():
    os.environ.setdefault('ATHERION_LOCAL_CASC', 'wow')
    sys.path.insert(0, PIPE)
    import retail_db2  # noqa: E402
    t = retail_db2.Tables()
    out = {'_build': build_version()}
    for name in TABLES:
        rows = [dict(r) for r in t[name]]
        if name == 'ItemSparse':
            rows = [{k: r.get(k) for k in KEEP_SPARSE} for r in rows]
        if name == 'PlayerCondition':
            rows = [{k: r.get(k) for k in ('ID', 'RaceMasks', 'ClassMask', 'CovenantID', 'ModifierTreeID', 'PrevQuestID',
                                           'CurrQuestID', 'CurrentCompletedQuestID', 'Achievement', 'MinLevel', 'Gender')}
                    for r in rows]
        out[name] = rows
        print(name, len(rows), flush=True)
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, 'retail_%s.pkl' % out['_build'])
    with open(path + '.tmp', 'wb') as f:
        pickle.dump(out, f, protocol=4)
    os.replace(path + '.tmp', path)
    print('wrote', path)
    return out


def load():
    path = os.path.join(CACHE, 'retail_%s.pkl' % build_version())
    if not os.path.exists(path):
        return refresh()
    with open(path, 'rb') as f:
        return pickle.load(f)


if __name__ == '__main__':
    refresh()
