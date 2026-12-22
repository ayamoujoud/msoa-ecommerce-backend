import json, logging, os, threading, time

import psycopg
from fastapi import FastAPI
from kafka import KafkaConsumer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("dashboard")

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://dashboard:dashboard_pwd@dashboard-db:5432/dashboard_db")
KAFKA = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")


def db():
    return psycopg.connect(DATABASE_URL)


def init_db():
    for _ in range(30):
        try:
            with db() as conn:
                conn.execute("""CREATE TABLE IF NOT EXISTS payments_view (
                    payment_id TEXT PRIMARY KEY, order_id TEXT, amount NUMERIC(12,2),
                    method TEXT, status TEXT)""")
                conn.execute("""CREATE TABLE IF NOT EXISTS shipments_view (
                    order_id TEXT PRIMARY KEY, status TEXT)""")
            return
        except psycopg.OperationalError:
            time.sleep(2)
    raise RuntimeError("PostgreSQL indisponible")


def apply_event(topic, event):
    data = event.get("data") or {}
    with db() as conn:
        if topic == "payments-events" and data.get("paymentId"):
            # upsert : un événement reçu deux fois ne compte qu'une fois
            conn.execute("""INSERT INTO payments_view VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (payment_id) DO UPDATE SET status = EXCLUDED.status
                WHERE payments_view.status <> 'REFUNDED'""",
                (data["paymentId"], data.get("orderId"), data.get("amount"),
                 data.get("method"), data.get("status")))
        elif topic == "shipping-events" and data.get("orderId"):
            conn.execute("""INSERT INTO shipments_view VALUES (%s, %s)
                ON CONFLICT (order_id) DO UPDATE SET status = EXCLUDED.status""",
                (data["orderId"], data.get("status") or event.get("eventType")))


def consume():
    while True:
        consumer = None
        try:
            consumer = KafkaConsumer(
                "payments-events", "shipping-events", bootstrap_servers=KAFKA,
                group_id="dashboard-service", auto_offset_reset="earliest",
                enable_auto_commit=False)
            for msg in consumer:
                try:
                    event = json.loads(msg.value)
                    if not isinstance(event, dict):
                        raise ValueError("format inattendu")
                except ValueError:
                    logger.warning("Message ignoré (%s)", msg.topic)
                else:
                    apply_event(msg.topic, event)
                    logger.info("Événement traité : %s", event.get("eventType"))
                consumer.commit()
        except Exception as e:
            logger.warning("Consommateur relancé : %s", e)
            if consumer:
                consumer.close(autocommit=False)
            time.sleep(5)


init_db()
threading.Thread(target=consume, daemon=True).start()
app = FastAPI(title="Dashboard Service")


@app.get("/api/dashboard")
def dashboard():
    with db() as conn:
        revenue = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM payments_view WHERE status = 'SUCCESS'").fetchone()[0]
        by_status = conn.execute("SELECT status, COUNT(*) FROM payments_view GROUP BY status").fetchall()
        by_method = conn.execute("SELECT method, SUM(amount) FROM payments_view WHERE status = 'SUCCESS' GROUP BY method").fetchall()
        shipments = conn.execute("SELECT status, COUNT(*) FROM shipments_view GROUP BY status").fetchall()
    return {
        "totalRevenue": float(revenue),
        "paymentsByStatus": dict(by_status),
        "revenueByMethod": {m: float(a) for m, a in by_method},
        "shipmentsByStatus": dict(shipments),
    }