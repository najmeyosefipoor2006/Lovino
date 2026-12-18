"""Make legacy asset paths work from every Django route."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def normalize(text):
    for folder in ("img", "fonts", "bootstrap"):
        text = re.sub(r"(?<![/\w])%s/" % folder, "/%s/" % folder, text)
    return text


def main():
    for path in sorted((ROOT / "templates").rglob("*.html")):
        original = path.read_text(encoding="utf-8")
        updated = normalize(original)
        if updated != original:
            path.write_text(updated, encoding="utf-8")

    data_path = ROOT / "core" / "data.py"
    original = data_path.read_text(encoding="utf-8")
    updated = normalize(original)
    if updated != original:
        data_path.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    main()
