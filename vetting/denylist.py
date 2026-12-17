"""Check resolved packages against the deny list. Needs Python 3.11+ and 'packaging'.

Usage: python denylist.py name==version [name==version ...]
"""
import sys
import tomllib
from pathlib import Path

from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version

DENY_FILE = Path(__file__).with_name("deny-list.toml")


def denial_reason(name: str, version: str, path: Path = DENY_FILE) -> str | None:
    """Return why this package is denied, or None if it is not on the list."""
    entries = tomllib.loads(path.read_text(encoding="utf-8"))["deny"]
    for entry in entries:
        # Canonical names stop "Lab_Vuln" slipping past "lab-vuln".
        if canonicalize_name(entry["name"]) != canonicalize_name(name):
            continue
        spec = SpecifierSet(entry.get("versions", ""))
        if "versions" not in entry or spec.contains(Version(version), prereleases=True):
            return entry["reason"]
    return None


def main(pins: list[str]) -> int:
    if not pins:
        print("Nothing to check.")
        return 2
    denied = False
    for pin in pins:
        name, _, version = pin.partition("==")
        reason = denial_reason(name, version)
        print(f"{'DENIED' if reason else 'not denied'}: {pin}" + (f" ({reason})" if reason else ""))
        denied = denied or reason is not None
    return 1 if denied else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
