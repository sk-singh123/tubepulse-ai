"""Zip the Chrome extension for a GitHub Release: dist/tubepulse-extension-<version>.zip"""

import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "apps/chrome-extension"
SHIP = ["manifest.json", "popup.html", "popup.js", "style.css", "url.js"]

if __name__ == "__main__":
    version = json.loads((SRC / "manifest.json").read_text())["version"]
    out = ROOT / "dist" / f"tubepulse-extension-{version}.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in SHIP:
            z.write(SRC / name, name)
    print(out, out.stat().st_size, "bytes")
