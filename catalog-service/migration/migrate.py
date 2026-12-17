import os
import sqlite3
import psycopg
from pathlib import Path

sqlite_path = Path(__file__).with_name("catalog.db")

sqlite_conn = sqlite3.connect(
    sqlite_path.resolve().as_uri() + "?mode=ro",
    uri=True
)

products = sqlite_conn.execute(
    "SELECT id, name, category, price, image, description FROM products"
).fetchall()

sqlite_conn.close()

with psycopg.connect(os.environ["CATALOG_DATABASE_URL"]) as conn:
    with conn.cursor() as cur:

        cur.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price NUMERIC(12,2) NOT NULL CHECK (price >= 0),
                image TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT ''
            )
        """)

        cur.executemany("""
            INSERT INTO products
            (id, name, category, price, image, description)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
        """, products)

print(f"Migration terminée : {len(products)} produits traités.")