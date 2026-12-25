"""Provision only the two pinned assets missing from the supplied archive."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {
    "toon.ts": "https://raw.githubusercontent.com/mromidev/claude-animated-shorts/main/templates/bridge/toon.ts",
    "three160.js": "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js",
}

if __name__ == "__main__":
    pins = (ROOT / "scripts/kit.mjs").read_text(encoding="utf8")
    target = ROOT / ".local"
    target.mkdir(exist_ok=True)
    for name, url in ASSETS.items():
        path = target / name
        if path.exists():
            content = path.read_bytes()
        else:
            with urlopen(url, timeout=60) as response:
                content = response.read(3000000)
        if f"asset('{name}','{sha256(content).hexdigest()}')" not in pins:
            raise RuntimeError(f"Unexpected {name} hash. Review upstream changes before updating the pin.")
        if not path.exists():
            path.write_bytes(content)
        print("Verified", name)
