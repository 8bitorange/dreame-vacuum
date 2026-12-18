"""Write a Markdown summary of what to look at in the staged upstream update.

It is a pointer for a human review, not proof that an update is safe.
"""

import base64
import json
import re
import subprocess
import zlib

COMPONENT = "custom_components/dreame_vacuum"
SENSITIVE = ("config_flow.py", "__init__.py", "diagnostics.py", "dreame/protocol.py", "manifest.json")
URL = re.compile(r"(?:https?|wss?|mqtts?)://[^\s\"'`<>)\\]{1,200}")
RISKY = re.compile(
    r"\b(?:eval|exec|compile|__import__|import_module|subprocess|os\.system|popen|pickle|marshal|ctypes"
    r"|CERT_NONE|verify=False|requires_auth = False)\b"
)
BLOB = re.compile(r'"(H4sI[A-Za-z0-9+/=]{40,})"')


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True).stdout.decode("utf-8", "replace")


def code(value: str) -> str:
    return "`" + value.replace("`", "'").strip()[:200] + "`"


def files(tree: str) -> dict[str, str]:
    """Python sources of a tree: HEAD, or the index for an empty name."""
    listing = git("ls-files", COMPONENT) if not tree else git("ls-tree", "-r", "--name-only", tree, COMPONENT)
    return {path: git("show", f"{tree}:{path}") for path in listing.splitlines() if path.endswith(".py")}


def strings(sources: dict[str, str]) -> set[str]:
    """Text entries of the compressed JSON lists (server names live in one)."""
    found = set()
    for source in sources.values():
        for blob in BLOB.findall(source):
            try:
                data = json.loads(zlib.decompress(base64.b64decode(blob), 47))
            except (ValueError, zlib.error):
                continue
            if isinstance(data, list):
                found.update(item for item in data if isinstance(item, str))
    return found


def lines(sources: dict[str, str]) -> set[str]:
    return {f"{path.removeprefix(COMPONENT + '/')}: {line.strip()}" for path, text in sources.items()
            for line in text.splitlines() if len(line) < 2000 and RISKY.search(line)}


def urls(sources: dict[str, str]) -> set[str]:
    return {url for text in sources.values() for url in URL.findall(text)}


def requirements(tree: str) -> set[str]:
    return set(json.loads(git("show", f"{tree}:{COMPONENT}/manifest.json"))["requirements"])


def section(title: str, items: set[str] | list[str]) -> str:
    ordered = sorted(items)
    body = "\n".join(f"- {code(item)}" for item in ordered[:40]) or "None"
    if len(ordered) > 40:
        body += f"\n- ...and {len(ordered) - 40} more"
    return f"### {title}\n{body}\n"


def main() -> None:
    old, new = files("HEAD"), files("")
    changed = git("diff", "--cached", "--name-only").splitlines()
    print("The card has been removed from this update. Check these before merging:\n")
    print(section("Login, network and setup files changed", [p for p in changed if p.endswith(SENSITIVE)]))
    print(section("New web addresses", urls(new) - urls(old)))
    print(section("New compressed strings (can include server names)", strings(new) - strings(old)))
    print(section("New lines that can run code or weaken security", lines(new) - lines(old)))
    print(section("Changed dependencies", requirements("") ^ requirements("HEAD")))
    print("An empty list does not prove the update is safe. Read the diff too.")


if __name__ == "__main__":
    main()
