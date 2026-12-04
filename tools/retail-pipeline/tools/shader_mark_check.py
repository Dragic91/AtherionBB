"""The shader pool's "finished" mark must name the SM3-to-SM5 translator it was made with (ledger LR50, perf2 and perf3).

  python -I pipeline/tools/shader_mark_check.py [--exe client/bin/Win/Atherion.exe]

The pool (CGxShaderHlsl.cpp) marks a program finished with a file beside its SM3 cache file; GxShaderReadyOrAsk answers "ready" on that file alone, and the draw then makes
the program, its SM5 translation read from the cache. A mark named by the SM3 source alone outlived 9020c3cb's edit of the translator: every old mark said ready for an SM5
no cache held, and the water's draw compiled SM5 on the main thread, a 1,144 ms frame in Elwynn's wood. The fix names the mark by GX_TRANSLATOR_TAG, the SHA-1 of the
translator's files, computed by Gx's CMakeLists.txt at configure time.

What this reads: Gx's CMakeLists.txt, evaluated as CMake would for the lines that make the tag (the files listed, their text read and appended, SHA-1, the substring, the
definition on CGxShaderHlsl.cpp; anything else is a fault); the translator's own files (the file defining D3d9ShaderToHlsl and the tree's files it includes); and
CGxShaderHlsl.cpp's every ".ok". Then, for each translator file, an edit (a byte appended) must change the tag: if not, a translator edit leaves old marks valid.
With --exe, the build must hold the mark name of the source as it is (".<tag>.ok"). It runs itself on mutations first and stops if one goes unseen.
"""
import argparse
import hashlib
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GX = os.path.join(ROOT, "client", "Engine", "Source", "Gx")
CMAKE = os.path.join(GX, "CMakeLists.txt")
HLSL = os.path.join(GX, "CGxDevice", "CGxShaderHlsl.cpp")
RESOURCES = os.path.join(GX, "CGxDeviceD3d11", "CGxD3d11Resources.cpp")
D3D11 = os.path.join(GX, "CGxDeviceD3d11")


def read(path):
    with open(path, "rb") as f:
        return f.read()


def translator_files():
    """The file that defines D3d9ShaderToHlsl, and the tree's files it includes (one level is all it has; deeper ones are followed too)."""
    defining = []
    for name in sorted(os.listdir(D3D11)):
        if name.endswith(".cpp") and re.search(rb"\bbool\s+D3d9ShaderToHlsl\s*\(", read(os.path.join(D3D11, name))):
            defining.append(os.path.join(D3D11, name))
    out, todo = [], list(defining)
    while todo:
        path = todo.pop(0)
        if path in out:
            continue
        out.append(path)
        for inc in re.findall(rb'#include\s+"([^"]+)"', read(path)):
            for base in (os.path.dirname(path), os.path.join(ROOT, "client")):
                full = os.path.normpath(os.path.join(base, inc.decode()))
                if os.path.isfile(full) and full.startswith(os.path.normpath(GX)):
                    todo.append(full)
                    break
    return defining, out


def tag_rule(cmake):
    """The CMake lines that make GX_TRANSLATOR_TAG, as a function of the files' bytes; (rule, faults). None for the rule if it can't be read."""
    faults = []
    m = re.search(r"set\(GX_TRANSLATOR_FILES\s+(.*?)\)", cmake, re.S)
    if not m:
        return None, ["CMakeLists.txt: no set(GX_TRANSLATOR_FILES ...): the mark names no translator"]
    listed = [os.path.normpath(t.replace("${CMAKE_CURRENT_SOURCE_DIR}", GX)) for t in m.group(1).split()]
    loop = re.search(r"foreach\((\w+)\s+\$\{GX_TRANSLATOR_FILES\}\)(.*?)endforeach\(\)", cmake, re.S)
    reads = loop and re.search(r"file\(READ\s+\$\{%s\}\s+(\w+)\)" % loop.group(1), loop.group(2))
    appends = reads and re.search(r'string\(APPEND\s+GX_TRANSLATOR_TEXT\s+"\$\{%s\}"\)' % reads.group(1), loop.group(2))
    if not appends:
        faults.append("CMakeLists.txt: the files' text isn't read and appended to GX_TRANSLATOR_TEXT in a foreach over GX_TRANSLATOR_FILES")
    sha = re.search(r'string\(SHA1\s+GX_TRANSLATOR_SHA\s+"([^"]*)"\)', cmake)
    if not sha:
        faults.append("CMakeLists.txt: no string(SHA1 GX_TRANSLATOR_SHA ...)")
    sub = re.search(r"string\(SUBSTRING\s+\$\{GX_TRANSLATOR_SHA\}\s+(\d+)\s+(\d+)\s+GX_TRANSLATOR_TAG\)", cmake)
    if not sub:
        faults.append("CMakeLists.txt: no string(SUBSTRING ${GX_TRANSLATOR_SHA} a n GX_TRANSLATOR_TAG)")
    define = re.search(r'set_source_files_properties\(\s*\$\{CMAKE_CURRENT_SOURCE_DIR\}/CGxDevice/CGxShaderHlsl\.cpp\s+PROPERTIES\s+COMPILE_DEFINITIONS\s+"GX_TRANSLATOR_TAG=\\"\$\{GX_TRANSLATOR_TAG\}\\""\)', cmake)
    if not define:
        faults.append("CMakeLists.txt: GX_TRANSLATOR_TAG isn't defined on CGxShaderHlsl.cpp, so the mark carries its default")
    if not re.search(r"CMAKE_CONFIGURE_DEPENDS\s+\$\{GX_TRANSLATOR_FILES\}", cmake):
        faults.append("CMakeLists.txt: the translator's files aren't CMAKE_CONFIGURE_DEPENDS, so an edit leaves the tag as configured before it")

    def rule(contents):
        if not define or not sub:
            return "0"      # the source's #ifndef default
        # file(READ) on Windows gives CRLF as LF: read by the build's own tag (--exe), 45fe3f2e9ee4 where the raw bytes' SHA-1 was b5c2722b1d18
        text = b"".join(contents[p].replace(b"\r\n", b"\n") for p in listed if p in contents) if appends else b""
        value = (sha.group(1) if sha else "").replace("${GX_TRANSLATOR_TEXT}", "\0TEXT\0")
        value = re.sub(r"\$\{\w+\}", "", value).encode().replace(b"\0TEXT\0", text)
        digest = hashlib.sha1(value).hexdigest()
        start, length = int(sub.group(1)), int(sub.group(2))
        return digest[start:start + length]
    return rule, faults


def mark_faults(source):
    faults = []
    ok = [m.start() for m in re.finditer(r'\.ok"', source)]
    body = re.search(r"std::string OkPath\(const std::string& path\) \{(.*?)\n\}", source, re.S)
    if not body or not re.search(r'"\."\s*GX_TRANSLATOR_TAG\s*"\.ok"', body.group(1)):
        faults.append('CGxShaderHlsl.cpp: OkPath does not name the mark by GX_TRANSLATOR_TAG (path + "." GX_TRANSLATOR_TAG ".ok")')
    inside = range(body.start(1), body.end(1)) if body else range(0)
    # PruneOlder reads the marks to delete those of another tag: it names no mark that answers ready (LR50 perf3)
    prune = re.search(r"static void PruneOlder\(\) \{(.*?)\n\}", source, re.S)
    pruning = range(prune.start(1), prune.end(1)) if prune else range(0)
    for at in ok:
        comment = source.rfind("//", source.rfind("\n", 0, at), at) != -1
        if at not in inside and at not in pruning and not comment:
            line = source.count("\n", 0, at) + 1
            faults.append("CGxShaderHlsl.cpp:%d: a mark named without OkPath, so without the translator's tag" % line)
    for fn in ("void MarkFinished", "bool GxShaderReadyOrAsk"):
        m = re.search(re.escape(fn) + r"\(.*?\n\}", source, re.S)
        if not m or "OkPath(" not in m.group(0):
            faults.append("CGxShaderHlsl.cpp: %s doesn't use OkPath" % fn.split()[-1])
    if not re.search(r'#ifndef GX_TRANSLATOR_TAG\s+#define GX_TRANSLATOR_TAG "', source):
        faults.append("CGxShaderHlsl.cpp: no default GX_TRANSLATOR_TAG")
    return faults


def body(text, head):
    m = re.search(re.escape(head) + r"[^{]*\{(.*?)\n\}", text, re.S)
    return m.group(1) if m else ""


def site_faults(source, resources, contents):
    """How a translation is compiled (its profile and flags) must come from the translator's files, so the tag covers it; its SM5 file is named by the tag (LR50 perf3, main's review)"""
    faults = []
    joined = b"".join(contents.values()).decode("utf-8", "replace")
    for macro in ("GX_TRANSLATED_VS_PROFILE", "GX_TRANSLATED_PS_PROFILE", "GX_TRANSLATED_FLAGS"):
        if not re.search(r"#define\s+%s" % macro, joined):
            faults.append("%s isn't defined in the translator's files: an edit of it leaves the tag" % macro)
    translate = body(resources, "static void TranslateForD3d11(")
    create = body(resources, "void CGxDeviceD3d11::IShaderCreateFor(")
    compile_ = body(resources, "CGxDeviceD3d11::ShaderData* CGxDeviceD3d11::ICompileShader(")
    for name, text in (("TranslateForD3d11", translate), ("IShaderCreateFor", create)):
        if not text:
            faults.append("CGxD3d11Resources.cpp: no %s" % name)
            continue
        if re.search(r'"[pv]s_5_0"|D3DCOMPILE_', text):
            faults.append("CGxD3d11Resources.cpp, %s: a profile or flags of its own, not the translator's" % name)
        if "GX_TRANSLATED_PS_PROFILE" not in text or "GX_TRANSLATED_VS_PROFILE" not in text:
            faults.append("CGxD3d11Resources.cpp, %s: not the translator's profiles" % name)
    if not re.search(r"GX_TRANSLATED_FLAGS[^;]*nullptr,\s*true\)", translate):
        faults.append("CGxD3d11Resources.cpp, TranslateForD3d11: not compiled as a translation (the translator's flags, its file named by the tag)")
    if not re.search(r"ICompileShader\([^;]*,\s*key,\s*true\)", create):
        faults.append("CGxD3d11Resources.cpp, IShaderCreateFor: ICompileShader not told it's a translation")
    if not re.search(r"translated \? GX_TRANSLATED_FLAGS", compile_) or not re.search(r"GxShaderCompileCached\([^;]*,\s*translated\)", compile_):
        faults.append("CGxD3d11Resources.cpp, ICompileShader: a translation not compiled by the translator's flags, or its file not named by the tag")
    if not re.search(r'translated \? "t" GX_TRANSLATOR_TAG "_"', body(source, "std::string CacheFile(")):
        faults.append("CGxShaderHlsl.cpp, CacheFile: a translation's file not named by the tag, so an older translator's can't be pruned")
    return faults


def check(cmake, source, contents, files, resources=None):
    rule, faults = tag_rule(cmake)
    faults += mark_faults(source)
    faults += site_faults(source, RESOURCES_TEXT if resources is None else resources, contents)
    tag = rule(contents) if rule else None
    if rule:
        for path in files:
            edited = dict(contents)
            edited[path] = contents[path] + b"\n// an edit\n"
            if rule(edited) == tag:
                faults.append("an edit of %s leaves the tag %s: every old mark stays valid for an SM5 no cache holds" % (os.path.relpath(path, ROOT), tag))
    return tag, faults


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default="")
    args = ap.parse_args()
    cmake = read(CMAKE).decode("utf-8", "replace")
    source = read(HLSL).decode("utf-8", "replace")
    defining, files = translator_files()
    if not defining:
        print("FAULT no file in CGxDeviceD3d11 defines D3d9ShaderToHlsl: the translator isn't where this check looks")
        return 1
    contents = {p: read(p) for p in files}
    global RESOURCES_TEXT
    RESOURCES_TEXT = read(RESOURCES).decode("utf-8", "replace")
    header = next(p for p in files if p.endswith(".h"))
    unmacro = dict(contents)
    unmacro[header] = re.sub(rb"#define GX_TRANSLATED_FLAGS[^\n]*", b"", contents[header])

    # the check on itself first: each mutation must fail
    mutations = [
        ("the translator's .cpp not listed", cmake.replace("${CMAKE_CURRENT_SOURCE_DIR}/CGxDeviceD3d11/ShaderTranslator.cpp", ""), source),
        ("the translator's .h not listed", cmake.replace("${CMAKE_CURRENT_SOURCE_DIR}/CGxDeviceD3d11/ShaderTranslator.h", ""), source),
        ("the SHA-1 of nothing", cmake.replace('string(SHA1 GX_TRANSLATOR_SHA "${GX_TRANSLATOR_TEXT}")', 'string(SHA1 GX_TRANSLATOR_SHA "${GX_TRANSLATOR_FILES}")'), source),
        ("the text not appended", cmake.replace('string(APPEND GX_TRANSLATOR_TEXT "${part}")', 'string(APPEND GX_TRANSLATOR_TEXT "")'), source),
        ("the definition not set", re.sub(r"set_source_files_properties\([^\n]*GX_TRANSLATOR_TAG[^\n]*\)", "", cmake), source),
        ("no configure dependency", cmake.replace("set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${GX_TRANSLATOR_FILES})", ""), source),
        ("the mark untagged", cmake, source.replace('return path + "." GX_TRANSLATOR_TAG ".ok";', 'return path + ".ok";')),
        ("ready read by the old name", cmake, source.replace("GetFileAttributesA(OkPath(path).c_str())", 'GetFileAttributesA((path + ".ok").c_str())')),
    ]
    R = RESOURCES_TEXT
    mutations = [m + (contents, R) for m in mutations] + [
        ("the pool's profile its own", cmake, source, contents, R.replace('info.m_isPixel ? GX_TRANSLATED_PS_PROFILE : GX_TRANSLATED_VS_PROFILE, GX_TRANSLATED_FLAGS', 'info.m_isPixel ? "ps_5_0" : "vs_5_0", GX_TRANSLATED_FLAGS')),
        ("the draw's compile not a translation", cmake, source, contents, R.replace("info, key, true);", "info, key);")),
        ("ICompileShader's flags its own", cmake, source, contents, R.replace("translated ? GX_TRANSLATED_FLAGS : D3DCOMPILE_OPTIMIZATION_LEVEL1", "D3DCOMPILE_OPTIMIZATION_LEVEL1")),
        ("the flags outside the translator", cmake, source, unmacro, R),
        ("a translation's file untagged", cmake, source.replace('translated ? "t" GX_TRANSLATOR_TAG "_" : ""', '""'), contents, R),
    ]
    unseen = 0
    for name, c, s, k, r in mutations:
        if (c, s, k, r) == (cmake, source, contents, R):
            print("MUTATION NOT APPLIED (its text is gone from the source): %s" % name)
            unseen += 1
            continue
        _, faults = check(c, s, k, files, r)
        print("mutation %-36s %s (%d faults)" % (name, "caught" if faults else "UNSEEN", len(faults)))
        unseen += not faults
    if unseen:
        print("FAULT the check missed %d of %d mutations: it proves nothing" % (unseen, len(mutations)))
        return 1

    tag, faults = check(cmake, source, contents, files)
    print("translator files: %s" % ", ".join(os.path.relpath(p, ROOT) for p in files))
    print("tag of the source as it is: %s; an edit of each of %d files changes it: %s" % (tag, len(files), "no" if faults else "yes"))
    if args.exe:
        exe = read(args.exe)
        want = (".%s.ok" % tag).encode()
        if want in exe:
            print("%s holds %s: built from this translator" % (args.exe, want.decode()))
        else:
            other = re.findall(rb"\.[0-9a-f]{12}\.ok", exe)
            faults.append("%s doesn't hold %s (it holds %s): built from another translator, or before the tag" % (args.exe, want.decode(), b", ".join(other).decode() or "none"))
    for f in faults:
        print("FAULT " + f)
    print("%s: %d faults" % ("FAIL" if faults else "PASS", len(faults)))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
