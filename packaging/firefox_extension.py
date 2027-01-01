"""Build an unsigned Firefox development ZIP from the shared extension source."""
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def write_firefox_zip(source, output):
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    manifest["permissions"].remove("favicon")
    manifest["host_permissions"] = ["http://127.0.0.1/*"]
    manifest["background"] = {"scripts": [manifest["background"]["service_worker"]]}
    # Keep the established Firefox ID so updates retain permissions and settings.
    manifest["browser_specific_settings"] = {
        "gecko": {"id": "wellbeing-local@example.invalid", "strict_min_version": "140.0"},
    }
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, indent=2) + "\n")
        for path in sorted(source.rglob("*")):
            if path.is_file() and path != source / "manifest.json":
                archive.write(path, path.relative_to(source))


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    manifest = json.loads((root / "extension" / "manifest.json").read_text(encoding="utf-8"))
    output = dist / f"Daybloom-Firefox-{manifest['version']}-development.zip"
    write_firefox_zip(root / "extension", output)
    print(output)
