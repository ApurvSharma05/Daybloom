"""Verify embedded files without modifying the user's tracker or history."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from zipfile import ZipFile

version = runpy.run_path("wellbeing/__init__.py")["__version__"]
exe = Path(f"dist/Wellbeing-{version}.exe").resolve()
payload = Path("build/runtime.zip")
assert payload.read_bytes() in exe.read_bytes()
with ZipFile(f"dist/Wellbeing-{version}-Windows-x64.zip") as release:
    assert release.testzip() is None and release.read(exe.name) == exe.read_bytes()
    for asset in (Path("README.md"), *Path("docs/images").glob("*")):
        if asset.is_file():
            assert release.read(asset.as_posix()) == asset.read_bytes(), f"Missing or stale: {asset}"
    expected_ext = {p.as_posix(): p.read_bytes() for p in Path("extension").rglob("*") if p.is_file()}
    for rel, content in expected_ext.items():
        assert release.read(rel) == content, f"Missing/stale in release ZIP: {rel}"
with ZipFile(f"dist/Wellbeing-Extension-{version}.zip") as ext_zip:
    assert ext_zip.testzip() is None
    for rel, content in expected_ext.items():
        short = rel.removeprefix("extension/")
        assert ext_zip.read(short) == content, f"Missing/stale in extension ZIP: {short}"
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    with ZipFile(payload) as z:
        assert z.testzip() is None
        assert not any(name.endswith((".db", ".log", "config.json", ".db-wal", ".db-shm")) for name in z.namelist())
        for name in z.namelist():
            if name.startswith("wellbeing/"):
                assert z.read(name) == Path(name).read_bytes()
        z.extractall(root)
    env = dict(os.environ, WELLBEING_LAUNCHER=str(exe), WELLBEING_DATA=td,
               TCL_LIBRARY=str(root/"tcl/tcl8.6"), TK_LIBRARY=str(root/"tcl/tk8.6"))
    code = ("import sys;sys.path[:]=['Lib','DLLs','Lib/site-packages','.'];"
            "import runpy;runpy.run_path('bootstrap.py',run_name='__main__')")
    proc = subprocess.run([sys.executable, "-I", "-B", "-S", "-c", code, "--self-test"],
                          env=env, cwd=root, timeout=60)
    if proc.returncode or not (root/"verified").is_file():
        log = root/"startup.log"
        raise RuntimeError(log.read_text() if log.exists() else "Self-test failed")
print("Release archive and isolated payload passed")

# The payload check alone cannot detect failures in the Windows extraction path.
subprocess.run([str(exe), "--self-test"], check=True, timeout=90)
print("Compiled launcher self-test passed")
