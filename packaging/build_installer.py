"""Build the Windows MSI with WiX 5 after running packaging/build.py."""
import runpy
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


root = Path(__file__).resolve().parents[1]
version = runpy.run_path(str(root / "wellbeing/__init__.py"))["__version__"]
launcher = root / "dist" / f"Daybloom-{version}.exe"
output = root / "dist" / f"Daybloom-{version}-Windows-x64-Preview.msi"
wix = sys.argv[1] if len(sys.argv) > 1 else "wix"
with TemporaryDirectory(prefix="installer-", dir=root / "build") as temp:
    assets = Path(temp)
    shutil.copytree(root / "extension", assets / "extension")
    shutil.copytree(root / "docs/images", assets / "docs/images")
    for name in ("README.md", "START-HERE.txt", "PRIVACY.md", "ROADMAP.md", "docs/DAYBLOOM_V2.md", "docs/index.html", "docs/EVALUATION.md"):
        shutil.copy2(root / name, assets / name)
    subprocess.run([wix, "build", "-arch", "x64", "-d", f"ProductVersion={version}",
                    "-d", f"Launcher={launcher}", "-d", f"Assets={assets}",
                    str(root / "packaging/installer.wxs"), "-o", str(output)], check=True)
print(output)
