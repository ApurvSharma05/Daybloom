"""Verify embedded files without modifying the user's tracker or history."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from zipfile import ZipFile

metadata = runpy.run_path("wellbeing/__init__.py")
version = metadata["__version__"]
product = metadata["PRODUCT_NAME"]
exe = Path(f"dist/{product}-{version}.exe").resolve()
payload = Path("build/runtime.zip")
assert payload.read_bytes() in exe.read_bytes()
with ZipFile(f"dist/{product}-{version}-Windows-x64.zip") as release:
    assert release.testzip() is None and release.read(exe.name) == exe.read_bytes()
    for asset in (Path("README.md"), Path("ROADMAP.md"), Path("docs/DAYBLOOM_V2.md"), Path("docs/EVALUATION.md"),
                  Path("docs/index.html"), Path("PRIVACY.md"), Path("START-HERE.txt"), *Path("docs/images").glob("*")):
        if asset.is_file():
            assert release.read(asset.as_posix()) == asset.read_bytes(), f"Missing or stale: {asset}"
    expected_ext = {p.as_posix(): p.read_bytes() for p in Path("extension").rglob("*") if p.is_file()}
    for rel, content in expected_ext.items():
        assert release.read(rel) == content, f"Missing/stale in release ZIP: {rel}"
with ZipFile(f"dist/{product}-Extension-{version}.zip") as ext_zip:
    assert ext_zip.testzip() is None
    for rel, content in expected_ext.items():
        short = rel.removeprefix("extension/")
        assert ext_zip.read(short) == content, f"Missing/stale in extension ZIP: {short}"
with ZipFile(f"dist/{product}-Firefox-{version}-development.zip") as firefox:
    assert firefox.testzip() is None
    manifest = json.loads(firefox.read("manifest.json"))
    assert manifest["version"] == version and manifest["short_name"] == product
    for rel, content in expected_ext.items():
        if rel != "extension/manifest.json":
            assert firefox.read(rel.removeprefix("extension/")) == content
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    with ZipFile(payload) as z:
        assert z.testzip() is None
        assert not any(name.endswith((".db", ".log", "config.json", ".db-wal", ".db-shm")) for name in z.namelist())
        for directory in ("wellbeing/web", "wellbeing/widget_themes"):
            for asset in Path(directory).rglob("*"):
                if asset.is_file():
                    assert asset.as_posix() in z.namelist(), f"Missing runtime asset: {asset}"
        for name in z.namelist():
            if name.startswith("wellbeing/"):
                assert z.read(name) == Path(name).read_bytes()
        z.extractall(root)
    tcl_root = root / "tcl"
    tcl_lib = next((str(p) for p in sorted(tcl_root.glob("tcl*")) if (p / "init.tcl").is_file()), "")
    tk_lib = next((str(p) for p in sorted(tcl_root.glob("tk*")) if (p / "tk.tcl").is_file()), "")
    env = dict(os.environ, WELLBEING_LAUNCHER=str(exe), WELLBEING_DATA=td)
    if tcl_lib:
        env["TCL_LIBRARY"] = tcl_lib
    if tk_lib:
        env["TK_LIBRARY"] = tk_lib
    code = ("import sys;sys.path[:]=['Lib','DLLs','Lib/site-packages','.'];"
            "import runpy;runpy.run_path('bootstrap.py',run_name='__main__')")
    proc = subprocess.run([sys.executable, "-I", "-B", "-S", "-c", code, "--self-test"],
                          env=env, cwd=root, timeout=60)
    if proc.returncode or not (root/"verified").is_file():
        log = root/"startup.log"
        raise RuntimeError(log.read_text() if log.exists() else "Self-test failed")
print("Release archive and isolated payload passed")

# The payload check alone cannot detect failures in the Windows extraction path.
with tempfile.TemporaryDirectory(dir=payload.parent.resolve()) as launch_tmp:
    subprocess.run([str(exe), "--self-test"], check=True, timeout=90,
                   env=dict(os.environ, TEMP=launch_tmp, TMP=launch_tmp))
print("Compiled launcher self-test passed")
