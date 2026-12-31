r"""Build with .venv\Scripts\python.exe packaging\build.py from the project root."""
import json
import os
import platform
import runpy
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from PIL import Image
from firefox_extension import write_firefox_zip

metadata = runpy.run_path("wellbeing/__init__.py")
version = metadata["__version__"]
product = metadata["PRODUCT_NAME"]
if sys.version_info[:2] != (3, 14) or platform.machine().lower() not in ("amd64", "x86_64"):
    raise SystemExit("Build with 64-bit CPython 3.14 on Windows")
manifest = json.loads(Path("extension/manifest.json").read_text())
if manifest["short_name"] != product:
    raise SystemExit("Extension product name mismatch")
if manifest["version"] != version:
    raise SystemExit("Extension version mismatch")
if f'AssemblyVersion("{version}.0")' not in Path("packaging/Launcher.cs").read_text():
    raise SystemExit("Launcher version mismatch")

base = Path(sys.base_prefix)
site = Path(sys.prefix) / "Lib/site-packages"
out = Path("dist")
work = Path("build")
out.mkdir(exist_ok=True)
work.mkdir(exist_ok=True)
icon = work / f"{product}.ico"
Image.open("extension/icons/icon128.png").save(icon, sizes=[(s,s) for s in (16,24,32,48,64,128)])
payload = work / "runtime.zip"

def tree(folder, target, skip=()):
    if not folder.is_dir():
        raise SystemExit(f"Missing runtime directory: {folder}")
    for root, dirs, files in os.walk(folder):
        dirs[:] = [name for name in dirs if name not in skip and name != "__pycache__"]
        for name in files:
            item = Path(root) / name
            if item.suffix not in (".pyc", ".pyo") and not name.startswith("_test"):
                z.write(item, Path(target) / item.relative_to(folder))

with ZipFile(payload, "w", ZIP_DEFLATED, compresslevel=6) as z:
    for f in ["pythonw.exe", "python3.dll", "python314.dll", "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"]:
        z.write(base / f, f)
    tree(base/"Lib", "Lib", ("site-packages","test","tests","idlelib","ensurepip","venv","turtledemo"))
    tree(base/"DLLs", "DLLs")
    tcl_root = base / "tcl"
    tcl_dirs = {}
    if tcl_root.is_dir():
        for child in sorted(tcl_root.iterdir()):
            if child.is_dir() and child.name.startswith(("tcl", "tk")):
                tcl_dirs["tcl/" + child.name] = child
    if not any(k.startswith("tcl/tcl") and (v / "init.tcl").is_file() for k, v in tcl_dirs.items()):
        import tkinter
        probe = tkinter.Tk()
        try:
            tcl_lib = Path(probe.tk.exprstring("$tcl_library"))
            tk_lib = Path(probe.tk.exprstring("$tk_library"))
        finally:
            probe.destroy()
        for lib_path, prefix in ((tcl_lib, "tcl"), (tk_lib, "tk")):
            if lib_path.is_dir():
                tcl_dirs["tcl/" + lib_path.name] = lib_path
            parent = lib_path.parent
            if parent.is_dir():
                for sib in sorted(parent.iterdir()):
                    if sib.is_dir() and sib.name.startswith(prefix) and ("tcl/" + sib.name) not in tcl_dirs:
                        # Include module dirs such as tcl8 / tcl9 alongside tcl9.0.
                        if sib.name in ("tcl8", "tcl9") or any(sib.glob("*.tcl")):
                            tcl_dirs["tcl/" + sib.name] = sib
    print("Bundling Tcl/Tk:", sorted(tcl_dirs), flush=True)
    for target, folder in sorted(tcl_dirs.items()):
        tree(folder, target)
    for name in ("PIL", "pystray", "cryptography", "cffi", "pycparser"):
        tree(site/name, "Lib/site-packages/"+name)
    z.write(site / "six.py", "Lib/site-packages/six.py")
    binaries = list(site.glob("_cffi_backend*.pyd"))
    if not binaries:
        raise SystemExit("Missing native cffi backend")
    for binary in binaries:
        z.write(binary, "Lib/site-packages/" + binary.name)
    for prefix in ("six", "pystray", "pillow", "cryptography", "cffi", "pycparser"):
        for folder in site.glob(prefix+"-*.dist-info"):
            tree(folder, "Lib/site-packages/"+folder.name)
    for f in Path("wellbeing").glob("*.py"):
        z.write(f)
    tree(Path("wellbeing/web"), "wellbeing/web")
    tree(Path("wellbeing/widget_themes"), "wellbeing/widget_themes")
    z.write("packaging/bootstrap.py", "bootstrap.py")
    z.write("tests/__init__.py")
    z.write("tests/windows_smoke.py")
compiler = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
exe = out/f"{product}-{version}.exe"
subprocess.run([str(compiler), "/nologo", "/target:winexe", "/platform:x64", "/optimize+",
                "/reference:System.IO.Compression.dll", "/reference:System.IO.Compression.FileSystem.dll",
                "/reference:System.Windows.Forms.dll", "/win32icon:"+str(icon),
                "/resource:"+str(payload)+",runtime.zip", "/out:"+str(exe), str(Path("packaging/Launcher.cs"))], check=True)
print(exe, exe.stat().st_size)

bundle = out/f"{product}-{version}-Windows-x64.zip"
ext_bundle = out/f"{product}-Extension-{version}.zip"
ext_files = sorted(p for p in Path("extension").rglob("*") if p.is_file())
with ZipFile(bundle, "w", ZIP_DEFLATED) as z:
    z.write(exe, exe.name)
    z.write("START-HERE.txt")
    for document in ("README.md", "ROADMAP.md", "docs/DAYBLOOM_V2.md", "docs/index.html", "docs/EVALUATION.md"):
        z.write(document)
    tree(Path("docs/images"), "docs/images")
    z.write("PRIVACY.md")
    for filename in ("LICENSE.txt", "NOTICE.txt"):
        z.write(Path("wellbeing/web/brands") / filename, "logo-credits/" + filename)
    for item in ext_files:
        z.write(item, item)
with ZipFile(bundle) as archive:
    if archive.testzip() is not None:
        raise RuntimeError("Damaged ZIP")
print(bundle, bundle.stat().st_size)

with ZipFile(ext_bundle, "w", ZIP_DEFLATED) as z:
    for item in ext_files:
        z.write(item, item.relative_to("extension"))
with ZipFile(ext_bundle) as archive:
    if archive.testzip() is not None:
        raise RuntimeError("Damaged extension ZIP")
print(ext_bundle, ext_bundle.stat().st_size)

firefox_bundle = out/f"{product}-Firefox-{version}-development.zip"
write_firefox_zip(Path("extension"), firefox_bundle)
with ZipFile(firefox_bundle) as archive:
    if archive.testzip() is not None:
        raise RuntimeError("Damaged Firefox extension ZIP")
print(firefox_bundle, firefox_bundle.stat().st_size)
