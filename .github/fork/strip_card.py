"""Remove the closed-source Dreame Vacuum Card from an upstream tree.

Run from the repository root. Exits non-zero if any trace of the card is left,
so an upstream change can not bring it back unnoticed.
"""

import base64
import json
import re
import sys
import zlib
from pathlib import Path

COMPONENT = Path("custom_components/dreame_vacuum")
FRONTEND = re.compile(rb'^FRONTEND: Final = \(\r?\n[ \t]*"[A-Za-z0-9+/=]*"\r?\n\)\r?\n(?:\r?\n)?', re.M)
BLOB = re.compile(rb'"(H4sI[A-Za-z0-9+/=]{40,})"')


def strip() -> None:
    (COMPONENT / "frontend.py").unlink(missing_ok=True)

    const = COMPONENT / "const.py"
    const.write_bytes(FRONTEND.sub(b"", const.read_bytes()))

    # Without these HACS installs the repository source, not a release zip
    hacs = Path("hacs.json")
    config = json.loads(hacs.read_text(encoding="utf-8"))
    config.pop("zip_release", None)
    config.pop("filename", None)
    hacs.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")


def problems() -> list[str]:
    found = []
    if b'ex.name != f"{__package__}.frontend"' not in (COMPONENT / "__init__.py").read_bytes():
        found.append("__init__.py no longer handles a missing frontend.py")
    for path in sorted(COMPONENT.rglob("*")):
        if path.suffix in (".js", ".mjs"):
            found.append(f"{path}: unexpected JavaScript file")
        if path.suffix != ".py":
            continue
        data = path.read_bytes()
        if b"api.tasshack.com" in data:
            found.append(f"{path}: contacts api.tasshack.com")
        if re.search(rb"^FRONTEND\b", data, re.M):
            found.append(f"{path}: still embeds FRONTEND")
        for blob in BLOB.findall(data):
            try:
                text = zlib.decompress(base64.b64decode(blob), 47)
            except (ValueError, zlib.error):
                continue
            if b"PROPRIETARY AND CONFIDENTIAL" in text:
                found.append(f"{path}: embeds the proprietary card")
    return found


if __name__ == "__main__":
    strip()
    if left := problems():
        sys.exit("Card not fully removed:\n- " + "\n- ".join(left))
    print("Card removed")
