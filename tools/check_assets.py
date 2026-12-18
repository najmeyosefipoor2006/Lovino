"""Report missing local media referenced by converted templates."""
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "templates"
CSS_URL = re.compile(r"url\(\s*['\"]?([^\"')]+)")


class AssetParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = []

    def handle_starttag(self, tag, attrs):
        self.paths.extend(value for key, value in attrs if key in {"src", "href"} and value)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    missing = {}
    for template in TEMPLATES.rglob("*.html"):
        content = template.read_text(encoding="utf-8")
        parser = AssetParser()
        parser.feed(content)
        for name in parser.paths + CSS_URL.findall(content):
            local_name = name.lstrip("/").split("?", 1)[0]
            if not local_name.startswith(("img/", "fonts/", "bootstrap/")):
                continue
            if not name.startswith("/") or not (ROOT / local_name).is_file():
                missing.setdefault(name, set()).add(template.name)
    for name, sources in sorted(missing.items()):
        print(name, "referenced by", ", ".join(sorted(sources)))
    print("Missing asset paths:", len(missing))
    return int(bool(missing))


if __name__ == "__main__":
    raise SystemExit(main())
