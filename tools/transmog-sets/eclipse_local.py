"""eclipse_local.py - run an Eclipse tool with retail_fetch reading any file its 69933 cache lacks from the owner's local 12.1.5.70961
install first (the 12.1.5-only pieces of overlay_70961.py: wago/CDN at 69933 have no such file, and retail_fetch.fetch_one would
retry with back-off for minutes per file). A FileDataID names one file for life (retail_fetch.fetch_at).

  python eclipse_local.py <eclipse tool .py> [args...]      (cwd = Eclipse-DEV, ECLIPSE_LINE=bb)"""
import os
import runpy
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ECL = r'E:\Bronzebeard\external\Eclipse-DEV'
for p in (r'\tools\midnight', r'\tools\lib', r'\tools', r'\tools\races'):
    sys.path.insert(0, ECL + p)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'retail-pipeline', 'tools'))
os.environ.setdefault('ATHERION_LOCAL_CASC', 'wow')
import retail_fetch as RF  # noqa: E402
import retail_cdn  # noqa: E402

_orig = RF.fetch_one


def fetch_one(fdid, tries=6):
    if fdid > 0 and not RF.have(fdid):
        try:
            if not retail_cdn.fetch([fdid]) and os.path.exists(retail_cdn.path(fdid)):
                os.makedirs(RF.ART, exist_ok=True)
                shutil.copyfile(retail_cdn.path(fdid), RF.path_of(fdid))
                return fdid, 'ok'
        except Exception:  # noqa: BLE001 - fall back to Eclipse's own fetch
            pass
    return _orig(fdid, tries)


RF.fetch_one = fetch_one
script = sys.argv[1]
sys.argv = sys.argv[1:]
runpy.run_path(script, run_name='__main__')
