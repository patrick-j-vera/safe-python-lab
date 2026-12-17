"""Build a tiny fake package index of harmless wheels. Standard library only.

Usage: python make_fake_index.py OUTPUT_DIR
"""
import base64
import hashlib
import json
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

# name, version, license, days since "upload", extra files
PACKAGES = [
    ("lab-good", "1.0.0", "MIT", 40, {}),
    ("lab-vuln", "1.0.0", "MIT", 200, {}),
    ("lab-vuln", "2.0.0", "MIT", 30, {}),
    ("lab-young", "1.0.0", "MIT", 2, {}),
    ("lab-gpl", "1.0.0", "GPL-3.0-only", 90, {}),
    # A .pth line starting with "import" runs at every Python start. This one only sets a variable.
    ("lab-suspicious", "1.0.0", "MIT", 60,
     {"lab_suspicious.pth": "import os; os.environ['LAB_PTH_RAN'] = '1'\n"}),
]


def record_line(path: str, data: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
    return f"{path},sha256={digest},{len(data)}"


def build_wheel(folder: Path, name: str, version: str, license_id: str, extra: dict) -> Path:
    module = name.replace("-", "_")
    info = f"{module}-{version}.dist-info"
    files = {
        f"{module}/__init__.py": f'"""Harmless lab package."""\n__version__ = "{version}"\n',
        f"{info}/METADATA": f"Metadata-Version: 2.4\nName: {name}\nVersion: {version}\n"
                            f"License-Expression: {license_id}\n",
        f"{info}/WHEEL": "Wheel-Version: 1.0\nGenerator: lab\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        **extra,
    }
    wheel = folder / f"{module}-{version}-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        record = []
        for path, text in files.items():
            data = text.encode()
            archive.writestr(path, data)
            record.append(record_line(path, data))
        record.append(f"{info}/RECORD,,")
        archive.writestr(f"{info}/RECORD", "\n".join(record) + "\n")
    return wheel


def main(out: str) -> None:
    root = Path(out)
    links: dict[str, list[str]] = {}
    uploaded = {}
    now = datetime.now(timezone.utc)
    for name, version, license_id, age, extra in PACKAGES:
        folder = root / "simple" / name
        folder.mkdir(parents=True, exist_ok=True)
        wheel = build_wheel(folder, name, version, license_id, extra)
        sha = hashlib.sha256(wheel.read_bytes()).hexdigest()
        links.setdefault(name, []).append(f'<a href="{wheel.name}#sha256={sha}">{wheel.name}</a><br>')
        uploaded[wheel.name] = (now - timedelta(days=age)).date().isoformat()
    for name, rows in links.items():
        (root / "simple" / name / "index.html").write_text("\n".join(rows) + "\n")
    (root / "simple" / "index.html").write_text(
        "\n".join(f'<a href="{n}/">{n}</a><br>' for n in links) + "\n")
    (root / "metadata.json").write_text(json.dumps(uploaded, indent=2) + "\n")
    print(f"Built {len(uploaded)} wheels in {root}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
