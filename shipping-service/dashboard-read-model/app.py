import json
import logging
import os
import sqlite3
import threading
from datetime import datetime, timezone
from fastapi import FastAPI
from kafka import KafkaConsumer

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("dashboard.read_model")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
TOPICS = os.getenv("KAFKA_TOPICS", "shipping-events").split(",")
DB_PATH = os.getenv("READ_MODEL_DB", "read_model.db")

app = FastAPI(title="Dashboard Read Model (CQRS)", version="1.0.0")


# --- 1. Base de données dédiée (Read Model) ---
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS shipments_view (
            shipment_id TEXT PRIMARY KEY,
            order_id TEXT UNIQUE,
            recipient_name TEXT,
            city TEXT,
            tracking_number TEXT,
            status TEXT,
            updated_at TEXT
        )
    """)
    conn.commit()
    conn.close()


def upsert_shipment(data: dict):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO shipments_view (
            shipment_id, order_id, recipient_name, city, tracking_number, status, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(shipment_id) DO UPDATE SET
            status = excluded.status,
            updated_at = excluded.updated_at
    """, (
        data.get("shipmentId"),
        data.get("orderId"),
        data.get("name"),
        data.get("city"),
        data.get("trackingNumber"),
        data.get("status"),
        data.get("updatedAt") or datetime.now(timezone.utc).isoformat()
    ))
    conn.commit()
    conn.close()


# --- 2. Kafka Consumer (met à jour le Read Model) ---
def start_kafka_consumer():
    logger.info("Connecting to Kafka at %s, topics=%s", KAFKA_BOOTSTRAP_SERVERS, TOPICS)
    try:
        consumer = KafkaConsumer(
            *TOPICS,
            bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
            group_id="dashboard-read-model-group",
            auto_offset_reset="earliest",
            enable_auto_commit=True,
            value_deserializer=lambda m: json.loads(m.decode("utf-8")),
        )
        logger.info("Kafka consumer started for Dashboard Read Model!")
        for message in consumer:
            event = message.value
            event_type = event.get("eventType")
            data = event.get("data", {})

            if event_type in ("ShipmentCreated", "ShipmentStatusUpdated", "ShipmentCancelled"):
                upsert_shipment(data)
                logger.info("Read Model updated from %s (orderId=%s, status=%s)",
                            event_type, data.get("orderId"), data.get("status"))
    except Exception as error:
        logger.error("Kafka consumer error: %s", error)


@app.on_event("startup")
def on_startup():
    init_db()
    thread = threading.Thread(target=start_kafka_consumer, daemon=True)
    thread.start()


# --- 3. REST Endpoint (Question 14.c) ---
@app.get("/api/dashboard")
def get_dashboard():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    rows = cur.execute("SELECT * FROM shipments_view ORDER BY updated_at DESC").fetchall()
    shipments = [dict(row) for row in rows]

    status_counts = {}
    for row in cur.execute("SELECT status, COUNT(*) as count FROM shipments_view GROUP BY status"):
        status_counts[row["status"]] = row["count"]

    conn.close()

    return {
        "summary": {
            "totalShipments": len(shipments),
            "byStatus": status_counts
        },
        "shipments": shipments
    }