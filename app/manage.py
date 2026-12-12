"""Адміністрування з консолі сервера:

    python -m app.manage create-key "назва"   – створити ключ (показується один раз)
    python -m app.manage list-keys            – список ключів (без самих ключів)
    python -m app.manage revoke-key ID        – вимкнути ключ
"""
import sys

from . import db
from .auth import create_key


def main(argv: list[str]) -> int:
    db.init_db()
    if len(argv) >= 2 and argv[0] == "create-key":
        with db.connect() as conn:
            print(create_key(conn, argv[1]))
        return 0
    if argv[:1] == ["list-keys"]:
        with db.connect() as conn:
            for r in conn.execute("SELECT id, name, active, created_at FROM api_keys"):
                print(f"{r['id']:>3}  {r['name']:<20} active={r['active']}  {r['created_at']}")
        return 0
    if len(argv) >= 2 and argv[0] == "revoke-key":
        with db.connect() as conn:
            conn.execute("UPDATE api_keys SET active = 0 WHERE id = ?", (int(argv[1]),))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
