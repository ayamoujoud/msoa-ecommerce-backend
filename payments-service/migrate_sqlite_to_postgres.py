"""Migration des paiements : SQLite (payments.db) -> PostgreSQL.

Usage : python migrate_sqlite_to_postgres.py --sqlite CHEMIN\\payments.db --pg-url URL_POSTGRES

Le script est idempotent : on peut le relancer sans créer de doublons.
"""
import argparse
import sqlite3
from datetime import datetime, timezone

import psycopg

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS payments (
    id         TEXT PRIMARY KEY,
    order_id   TEXT          NOT NULL,
    user_id    TEXT,
    amount     NUMERIC(12,2) NOT NULL CHECK (amount >= 0),
    method     TEXT          NOT NULL,
    status     TEXT          NOT NULL
               CHECK (status IN ('SUCCESS', 'FAILED', 'PENDING', 'REFUNDED')),
    created_at TIMESTAMPTZ   NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_one_success_per_order
    ON payments (order_id) WHERE status = 'SUCCESS';
CREATE INDEX IF NOT EXISTS ix_payments_order ON payments (order_id);
CREATE INDEX IF NOT EXISTS ix_payments_user  ON payments (user_id);
"""


def parse_ts(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:  # horodatage sans fuseau -> on suppose UTC
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sqlite", required=True, help="chemin du fichier payments.db")
    parser.add_argument("--pg-url", required=True, help="URL de connexion PostgreSQL")
    args = parser.parse_args()

    # 1) Lecture de SQLite
    src = sqlite3.connect(args.sqlite)
    src.row_factory = sqlite3.Row
    columns = {r["name"] for r in src.execute("PRAGMA table_info(payments)")}
    rows = src.execute("SELECT * FROM payments").fetchall()
    print(f"SQLite : {len(rows)} paiement(s) trouvé(s)")

    # 2) Écriture dans PostgreSQL (une seule transaction : tout ou rien)
    with psycopg.connect(args.pg_url) as pg:
        pg.execute(SCHEMA_SQL)
        inserted = 0
        for r in rows:
            user_id = r["user_id"] if "user_id" in columns else None
            cur = pg.execute(
                """
                INSERT INTO payments (id, order_id, user_id, amount, method, status, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO NOTHING
                """,
                (
                    r["id"], r["order_id"], user_id, r["amount"],
                    r["method"], r["status"], parse_ts(r["created_at"]),
                ),
            )
            inserted += cur.rowcount
        total = pg.execute("SELECT count(*) FROM payments").fetchone()[0]

    print(f"PostgreSQL : {inserted} ligne(s) insérée(s), {total} au total dans payments")
    if total < len(rows):
        raise SystemExit("ATTENTION : il manque des lignes après la migration")
    print("Migration terminée avec succès")


if __name__ == "__main__":
    main()