"""Verify that converted templates contain no legacy PHP page links."""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")

import django

django.setup()

LEGACY_REFERENCE = re.compile(r"(?:href|action)\s*=\s*[\'][^\']*\.php(?:[?#][^\']*)?[\']", re.I)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    found = []
    for path in sorted((ROOT / "templates").rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        for match in LEGACY_REFERENCE.finditer(text):
            found.append((path.relative_to(ROOT), match.group(0)))

    if found:
        for path, reference in found:
            print("legacy reference: %s: %s" % (path, reference))
        return 1

    print("No legacy PHP links found in templates.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
