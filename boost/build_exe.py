"""Builds BOOST.exe with PyInstaller: a standalone Windows program (Python, numpy, Pillow inside).

    python boost/build_exe.py          -> BOOST.exe in the project folder
    python3 boost/build_exe.py         -> on a Mac: work/exe_build/dist/BOOST.app (1.1.0, built by GitHub Actions,
                                          .github/workflows/mac.yml; one folder app instead of one file, no copy)

The exe carries the Python runtime, the libraries and BOOST itself as code.zip (boost/, tools/, the editors:
the positive list of repo_sync.py). At start exe_entry.py unpacks it next to the exe (EINE-DATEI.md, early form
13.12.: one file to hand out; the files then lie in the project folder as before). Tool scripts run inside the exe ("BOOST.exe --run x.py").
All modules the tools import are collected here, because PyInstaller cannot see them.
"""
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
WORK = os.path.join(ROOT, "work", "exe_build")
MAC = sys.platform == "darwin"


def tool_imports():
    """top-level modules imported anywhere in tools/ and boost/ (minus the tools themselves)"""
    fig = os.path.join(TOOLS, "figuren")             # character build tool (16.12.): its modules import each other
    own = {f[:-3] for f in os.listdir(TOOLS) if f.endswith(".py")} | {"boost", "werkzeuge", "convert", "build_exe", "exe_entry", "repo_sync", "cloud_ordner", "version", "dialoge", "plattform"}
    own |= {f[:-3] for f in os.listdir(fig) if f.endswith(".py")} if os.path.isdir(fig) else set()
    mods = {"colorsys", "random"}                    # imported inside functions of tools/figuren
    for d in (TOOLS, HERE) + ((fig,) if os.path.isdir(fig) else ()):
        for f in os.listdir(d):
            if not f.endswith(".py"):
                continue
            src = open(os.path.join(d, f), encoding="utf-8", errors="replace").read()
            for m in re.finditer(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w., ]+))", src, re.M):
                names = [m.group(1)] if m.group(1) else [x.strip().split(" ")[0] for x in m.group(2).split(",")]
                for n in names:
                    top = n.split(".")[0]
                    if top and top not in own and not top.startswith("_"):
                        mods.add(top)
    usable = []
    for m in sorted(mods):
        try:
            __import__(m)
            usable.append(m)
        except Exception:
            print("übersprungen (nicht installiert):", m)
    return usable


LIZENZEN = (("LICENSE", "boost/lizenzen/LICENSE.txt"), ("THIRD-PARTY-NOTICES.md", "boost/lizenzen/THIRD-PARTY-NOTICES.md"))


def code_zip():
    """boost/ and tools/ (positive list of repo_sync.py: own code only, never game data) -> work/exe_build/code.zip;
    the exe carries it and unpacks it next to itself (exe_entry.py), so BOOST.exe is ONE file to hand out"""
    import time
    import zipfile
    sys.path.insert(0, HERE)
    import repo_sync
    os.makedirs(WORK, exist_ok=True)
    ziel = os.path.join(WORK, "code.zip")
    stand = time.strftime("%Y%m%d%H%M%S")
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("STAND", stand)
        for rel in repo_sync.FILES:
            src = os.path.join(ROOT, *rel.split("/"))
            if os.path.exists(src):
                z.write(src, rel)
            else:
                print("fehlt (nicht in der exe):", rel)
        for name, rel in LIZENZEN:                 # MIT licence + third-party notices (Community 13.12.): next to the code
            src = os.path.join(repo_sync.REPO_TEXTS, name)
            if not os.path.exists(src):            # built from the git repository (GitHub Actions): texts at its root
                src = os.path.join(ROOT, name)
            if os.path.exists(src):
                z.write(src, rel)
            else:
                print("fehlt (Lizenztext nicht in der exe):", name)
    print("Code-Paket:", len(repo_sync.FILES), "Dateien, Stand", stand)
    return ziel


def versions_datei():
    """Windows version resource (file properties: product, version) from boost/version.py -> work/exe_build/version.txt"""
    sys.path.insert(0, HERE)
    from version import VERSION
    t = tuple(int(x) for x in (VERSION.split(".") + ["0", "0", "0"])[:4])
    ziel = os.path.join(WORK, "version.txt")
    os.makedirs(WORK, exist_ok=True)
    felder = {"CompanyName": "BOOST", "FileDescription": "BOOST - Builder Of Original Stages & Tracks",
              "FileVersion": VERSION, "InternalName": "BOOST", "OriginalFilename": "BOOST.exe",
              "ProductName": "BOOST", "ProductVersion": VERSION, "LegalCopyright": "MIT License"}
    with open(ziel, "w", encoding="utf-8") as f:
        f.write("VSVersionInfo(\n  ffi=FixedFileInfo(filevers=%r, prodvers=%r, mask=0x3f, flags=0x0, OS=0x40004,\n"
                "    fileType=0x1, subtype=0x0, date=(0, 0)),\n  kids=[\n    StringFileInfo([StringTable('040704B0', [\n" % (t, t))
        f.write(",\n".join("      StringStruct(%r, %r)" % kv for kv in felder.items()))
        f.write("])]),\n    VarFileInfo([VarStruct('Translation', [0x0407, 1200])])\n  ]\n)\n")
    print("Version:", VERSION)
    return ziel


def main_mac():
    """Mac: BOOST.app (onedir, windowed). One file is no option there: a one-file app unpacks itself on every start
    and Gatekeeper checks it each time. The app carries code.zip like the exe; exe_entry unpacks it into the project
    folder (~/BOOST Riders). Only ad-hoc signed (no Apple developer account): first start via right click -> Open."""
    from version import VERSION
    paket = code_zip()
    hidden = tool_imports() + ["tkinter", "tkinter.filedialog", "tkinter.messagebox", "cloud_ordner", "plattform", "dialoge",
                               "PIL.Image", "PIL.ImageDraw", "PIL.ImageFont", "PIL.ImageFilter", "PIL.ImageOps", "PIL.ImageStat",
                               "numpy", "runpy"]
    print("Module:", ", ".join(hidden))
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--windowed", "--name", "BOOST",
            "--osx-bundle-identifier", "io.github.ridersoverclocked.boost",
            "--distpath", os.path.join(WORK, "dist"), "--workpath", os.path.join(WORK, "build"),
            "--specpath", WORK, "--paths", HERE, "--collect-submodules", "numpy", "--collect-submodules", "PIL"]
    icns = os.path.join(HERE, "launcher", "boost.icns")
    ico = os.path.join(HERE, "launcher", "boost.ico")
    if os.path.exists(icns) or os.path.exists(ico):    # PyInstaller turns the .ico into .icns itself (needs Pillow)
        args += ["--icon", icns if os.path.exists(icns) else ico]
    for m in hidden:
        args += ["--hidden-import", m]
    args += ["--add-data", paket + os.pathsep + "."]
    args.append(os.path.join(HERE, "exe_entry.py"))
    subprocess.run(args, check=True, cwd=ROOT)
    app = os.path.join(WORK, "dist", "BOOST.app")
    plist = os.path.join(app, "Contents", "Info.plist")
    import plistlib
    with open(plist, "rb") as f:
        info = plistlib.load(f)
    info.update(CFBundleShortVersionString=VERSION, CFBundleVersion=VERSION, CFBundleDisplayName="BOOST",
                NSHumanReadableCopyright="MIT License", LSMinimumSystemVersion=info.get("LSMinimumSystemVersion", "11.0"),
                NSAppleEventsUsageDescription="BOOST zeigt Datei-Auswahl und Meldungen über AppleScript an.",
                LSUIElement=True)   # no Dock icon: BOOST has no own window loop (it would bounce / "not responding"),
                                    # the browser window is its face; closing it ends BOOST
    with open(plist, "wb") as f:
        plistlib.dump(info, f)
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", app], check=False)   # plist changed: sign again (ad hoc)
    print("fertig:", app)


def main():
    if MAC:
        return main_mac()
    paket = code_zip()
    hidden = tool_imports() + ["tkinter", "tkinter.filedialog", "tkinter.messagebox", "ctypes", "ctypes.wintypes", "cloud_ordner", "plattform", "PIL.Image", "PIL.ImageDraw", "PIL.ImageFont",
                               "PIL.ImageFilter", "PIL.ImageOps", "PIL.ImageStat", "numpy", "runpy"]
    print("Module:", ", ".join(hidden))
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed", "--name", "BOOST",
            "--icon", os.path.join(HERE, "launcher", "boost.ico"), "--version-file", versions_datei(),
            "--distpath", os.path.join(WORK, "dist"), "--workpath", os.path.join(WORK, "build"),
            "--specpath", WORK, "--paths", HERE, "--collect-submodules", "numpy", "--collect-submodules", "PIL"]
    for m in hidden:
        args += ["--hidden-import", m]
    args += ["--add-data", paket + os.pathsep + "."]
    args.append(os.path.join(HERE, "exe_entry.py"))
    subprocess.run(args, check=True, cwd=ROOT)
    shutil.copy2(os.path.join(WORK, "dist", "BOOST.exe"), os.path.join(ROOT, "BOOST.exe"))
    print("fertig:", os.path.join(ROOT, "BOOST.exe"), "%.1f MB" % (os.path.getsize(os.path.join(ROOT, "BOOST.exe")) / 2 ** 20))


if __name__ == "__main__":
    main()
