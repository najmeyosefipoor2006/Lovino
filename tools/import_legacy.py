"""Import missing rows from mm.sql without overwriting application data."""
import os
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")

import django

django.setup()

from core.app import Order, Quiz, User  # noqa: E402  (needs django.setup first)

INSERT = re.compile(
    r"INSERT INTO `(\w+)` \(([^)]*)\) VALUES\s*(.*?);", re.S
)


def split_values(blob):
    """Yield one tuple of raw column values per (...) group."""
    row = []
    field = []
    in_string = False
    escaped = False
    for char in blob:
        if in_string:
            if escaped:
                field.append({"n": "\n", "t": "\t", "r": "\r"}.get(char, char))
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == "'":
                in_string = False
            else:
                field.append(char)
            continue
        if char == "'":
            in_string = True
        elif char == ",":
            row.append("".join(field).strip())
            field = []
        elif char == ")":
            row.append("".join(field).strip())
            field = []
            yield row
            row = []
        elif char == "(":
            row = []
            field = []
        else:
            field.append(char)


def parse_datetime(value):
    if not value or value.upper() == "NULL":
        return None
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sql = (ROOT / "mm.sql").read_text(encoding="utf-8")

    tables = {}
    for table, columns, blob in INSERT.findall(sql):
        names = [name.strip(" `") for name in columns.split(",")]
        tables.setdefault(table, []).extend(
            dict(zip(names, row)) for row in split_values(blob)
        )

    User.objects.bulk_create(
        [
            User(
                id=int(row["id"]),
                username=row["username"],
                phone=row["phone"],
                gender=row["gender"],
                password=row["password"],
                created_at=parse_datetime(row["created_at"]),
            )
            for row in tables.get("users", [])
        ],
        ignore_conflicts=True,
    )

    Order.objects.bulk_create(
        [
            Order(
                id=int(row["id"]),
                user_id=int(row["user_id"]),
                order_date=parse_datetime(row["order_date"]),
                total=row["total"],
                status=row["status"],
                items_count=int(row["items_count"]),
            )
            for row in tables.get("orders", [])
        ],
        ignore_conflicts=True,
    )

    Quiz.objects.bulk_create(
        [
            Quiz(
                id=int(row["id"]),
                user_id=int(row["user_id"]),
                code=None if row["code"].upper() == "NULL" else row["code"],
                profile_json=row["profile_json"],
                created_at=parse_datetime(row["created_at"]),
            )
            for row in tables.get("quizzes", [])
        ],
        ignore_conflicts=True,
    )

    print(
        "imported %d users, %d orders, %d quizzes"
        % (User.objects.count(), Order.objects.count(), Quiz.objects.count())
    )


if __name__ == "__main__":
    main()
