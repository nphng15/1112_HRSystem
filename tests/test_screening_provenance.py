import sqlite3

from backend.app import db as dbx


def test_legacy_screening_table_gets_ranker_provenance_columns():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE screening_results (screening_id TEXT PRIMARY KEY)")

    dbx._ensure_screening_provenance(conn)

    columns = {row["name"] for row in conn.execute("PRAGMA table_info(screening_results)")}
    assert {"ranker_name", "model_version"}.issubset(columns)
