#!/usr/bin/env python3
"""Shared helpers for the private asset pack (D-032): which archive wins each client path, and BLP -> image.

Reuses the load-order + BLP logic of launcher/tools/extract-client-art.py (single source of truth).
The client is opened READ-ONLY; mpqcli extracts single files into a temp folder.
"""
import importlib.util, os, re, subprocess, tempfile, shutil, sys, threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mpq_read  # noqa: E402

ROW = re.compile(r"^(\d+)\s+(\S+)\s+(?:(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\s+)?(\S.*)$")

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "bb_extract_client_art", os.path.join(HERE, "..", "..", "launcher", "tools", "extract-client-art.py"))
eca = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(eca)

archives, load_key, open_blp, native = eca.archives, eca.load_key, eca.open_blp, eca.native


def detailed_listing(listings, rel):
    """Rows (size, date, path) from listings/detailed/Data_<rel>.txt ('<size> <locale> <date> <time>  <path>')."""
    p = os.path.join(listings, "detailed", "Data_" + rel.replace(os.sep, "_").replace("/", "_") + ".txt")
    rows = []
    if not os.path.exists(p):
        for path in eca.listing(None, rel, None, listings):
            rows.append((None, None, path))
        return rows
    with open(p, encoding="latin-1") as fh:
        for line in fh:
            line = line.rstrip("\r\n").lstrip()
            if not line.strip():
                continue
            m = ROW.match(line)  # base archives carry no date column
            if not m:
                continue
            rows.append((int(m.group(1)), m.group(3), m.group(4).strip()))
    return rows


def build_index(client, listings):
    """lower(path) -> {'archive': rel, 'path': path, 'size': n, 'date': d, 'overrides': [earlier archives]}."""
    win = {}
    for rel in archives(client):  # low -> high priority
        for size, date, path in detailed_listing(listings, rel):
            k = path.lower()
            prev = win.get(k)
            win[k] = {"archive": rel.replace(os.sep, "/"), "path": path, "size": size, "date": date,
                      "overrides": (prev["overrides"] + [prev["archive"]]) if prev else []}
    return win


_MPQS, _MPQ_LOCK = {}, threading.Lock()


def _native_read(client, archive_rel, inner):
    """Read with the built-in reader (one open per archive, a lock per archive). None if unsupported."""
    path = os.path.join(client, "Data", archive_rel)
    with _MPQ_LOCK:
        if path not in _MPQS:
            try:
                _MPQS[path] = (mpq_read.MPQ(path), threading.Lock())
            except Exception:  # noqa: BLE001
                _MPQS[path] = (None, None)
        arc, lock = _MPQS[path]
    if arc is None:
        return None
    try:
        with lock:
            return arc.read(inner)
    except Exception:  # noqa: BLE001 - KeyError / NotImplementedError / zlib error -> mpqcli fallback
        return None


def extract(client, mpqcli, archive_rel, inner, dest_dir):
    """Extract one file from one archive; returns the local file path or None."""
    tmp = tempfile.mkdtemp(prefix="bb-x-", dir=dest_dir)
    data = _native_read(client, archive_rel, inner)
    if data is not None:
        out = os.path.join(tmp, inner.replace("/", "\\").split("\\")[-1])
        with open(out, "wb") as fh:
            fh.write(data)
        return out
    try:
        arc = os.path.join(client, "Data", archive_rel)
        subprocess.run([mpqcli, "extract", "-f", inner, "-o", native(tmp, mpqcli), native(arc, mpqcli)],
                       capture_output=True, check=False)
        files = [os.path.join(r, f) for r, _, fs in os.walk(tmp) for f in fs]
        if not files:
            shutil.rmtree(tmp, ignore_errors=True)
            return None
        return files[0]
    except Exception:  # noqa: BLE001
        shutil.rmtree(tmp, ignore_errors=True)
        return None
