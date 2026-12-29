
import sys
import os
import sqlite3

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

SCHEMA_PATH = os.path.join("backend", "app", "db", "schema.sql")
DB_PATH = os.environ.get("HR_DB_PATH", os.path.join("data", "hr_system.db"))


def init_db(db_path: str = DB_PATH, schema_path: str = SCHEMA_PATH) -> None:
    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(schema_sql)
        conn.commit()

        cur = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
        tables = [r[0] for r in cur.fetchall()]
        print(f"Khoi tao DB tai: {db_path}")
        print(f"Cac bang da tao ({len(tables)}): {', '.join(tables)}")
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
