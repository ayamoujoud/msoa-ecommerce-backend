
import json
import logging
import os
import threading
import time

import psycopg
from fastapi import FastAPI
from kafka import KafkaConsumer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("dashboard")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://dashboard:dashboard_pwd@dashboard-db:5432/dashboard_db"
)

KAFKA = os.getenv(
    "KAFKA_BOOTSTRAP_SERVERS",
    "kafka:9092"
)


def db():
    return psycopg.connect(DATABASE_URL)


# Initialisation du Read Model
def init_db():
    for _ in range(30):
        try:
            with db() as conn:

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS payments_view (
                        payment_id TEXT PRIMARY KEY,
                        order_id TEXT,
                        amount NUMERIC(12,2),
                        method TEXT,
                        status TEXT
                    )
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS shipments_view (
                        order_id TEXT PRIMARY KEY,
                        status TEXT
                    )
                """)

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS inventory_view (
                        product_id INTEGER PRIMARY KEY,
                        quantity_available INTEGER NOT NULL,
                        quantity_reserved INTEGER NOT NULL,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                """)

            return

        except psycopg.OperationalError:
            time.sleep(2)

    raise RuntimeError("PostgreSQL indisponible")


# Traitement des événements Kafka
def apply_event(topic, event):
    data = event.get("data") or {}

    with db() as conn:

        # Payments
        if topic == "payments-events" and data.get("paymentId"):

            conn.execute("""
                INSERT INTO payments_view
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (payment_id)
                DO UPDATE SET status = EXCLUDED.status
                WHERE payments_view.status <> 'REFUNDED'
            """, (
                data["paymentId"],
                data.get("orderId"),
                data.get("amount"),
                data.get("method"),
                data.get("status")
            ))

        # Shipping
        elif topic == "shipping-events" and data.get("orderId"):

            conn.execute("""
                INSERT INTO shipments_view
                VALUES (%s, %s)
                ON CONFLICT (order_id)
                DO UPDATE SET status = EXCLUDED.status
            """, (
                data["orderId"],
                data.get("status") or event.get("eventType")
            ))

        # Inventory
        elif topic == "inventory-events" and data.get("productId") is not None:

            if event.get("eventType") == "StockDeleted":

                conn.execute("""
                    DELETE FROM inventory_view
                    WHERE product_id = %s
                """, (
                    data["productId"],
                ))

            else:

                conn.execute("""
                    INSERT INTO inventory_view (
                        product_id,
                        quantity_available,
                        quantity_reserved
                    )
                    VALUES (%s, %s, %s)
                    ON CONFLICT (product_id)
                    DO UPDATE SET
                        quantity_available = EXCLUDED.quantity_available,
                        quantity_reserved = EXCLUDED.quantity_reserved,
                        updated_at = CURRENT_TIMESTAMP
                """, (
                    data["productId"],
                    data["quantityAvailable"],
                    data["quantityReserved"]
                ))


# Consommateur Kafka
def consume():
    while True:
        consumer = None

        try:
            consumer = KafkaConsumer(
                "payments-events",
                "shipping-events",
                "inventory-events",
                bootstrap_servers=KAFKA,
                group_id="dashboard-service",
                auto_offset_reset="earliest",
                enable_auto_commit=False
            )

            for msg in consumer:

                try:
                    event = json.loads(msg.value)

                    if not isinstance(event, dict):
                        raise ValueError("Invalid event")

                except ValueError:
                    logger.warning("Message Kafka invalide")

                else:
                    apply_event(msg.topic, event)

                    logger.info(
                        "Event processed: %s",
                        event.get("eventType")
                    )

                consumer.commit()

        except Exception as e:
            logger.warning("Kafka consumer restarted: %s", e)

            if consumer:
                consumer.close(autocommit=False)

            time.sleep(5)


# Démarrage
init_db()

threading.Thread(
    target=consume,
    daemon=True
).start()

app = FastAPI(title="Dashboard Service")


# Endpoint REST
@app.get("/api/dashboard")
def dashboard():

    with db() as conn:

        revenue = conn.execute("""
            SELECT COALESCE(SUM(amount), 0)
            FROM payments_view
            WHERE status = 'SUCCESS'
        """).fetchone()[0]

        by_status = conn.execute("""
            SELECT status, COUNT(*)
            FROM payments_view
            GROUP BY status
        """).fetchall()

        by_method = conn.execute("""
            SELECT method, SUM(amount)
            FROM payments_view
            WHERE status = 'SUCCESS'
            GROUP BY method
        """).fetchall()

        shipments = conn.execute("""
            SELECT status, COUNT(*)
            FROM shipments_view
            GROUP BY status
        """).fetchall()

        inventory = conn.execute("""
            SELECT
                COUNT(*),
                COALESCE(SUM(quantity_available), 0),
                COALESCE(SUM(quantity_reserved), 0),
                COUNT(*) FILTER (
                    WHERE quantity_available = 0
                )
            FROM inventory_view
        """).fetchone()

        products = conn.execute("""
            SELECT
                product_id,
                quantity_available,
                quantity_reserved
            FROM inventory_view
            ORDER BY product_id
        """).fetchall()

    return {
        "totalRevenue": float(revenue),

        "paymentsByStatus": dict(by_status),

        "revenueByMethod": {
            method: float(amount)
            for method, amount in by_method
        },

        "shipmentsByStatus": dict(shipments),

        "inventory": {
            "totalProducts": inventory[0],
            "availableStock": inventory[1],
            "reservedStock": inventory[2],
            "outOfStockProducts": inventory[3],

            "products": [
                {
                    "productId": product[0],
                    "quantityAvailable": product[1],
                    "quantityReserved": product[2]
                }
                for product in products
            ]
        }
    }
