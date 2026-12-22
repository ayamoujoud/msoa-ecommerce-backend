import json, logging, os, threading, time
from kafka import KafkaConsumer

logger = logging.getLogger("payments.saga")

def _run(refund):
    while True:
        consumer = None
        try:
            consumer = KafkaConsumer(
                "orders-events", "shipping-events",
                bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
                group_id="payments-service",
                auto_offset_reset="earliest",
                enable_auto_commit=False,
            )
            for msg in consumer:
                try:
                    event = json.loads(msg.value)
                    kind = event.get("eventType")
                    order_id = event.get("data", {}).get("orderId")
                except (ValueError, AttributeError):
                    kind = order_id = None
                if kind in ("OrderCancelled", "ShipmentFailed") and order_id:
                    try:
                        refund(order_id)
                    except Exception as e:
                        if getattr(e, "status_code", None) != 404:
                            raise
                        logger.info("Rien à rembourser pour %s", order_id)
                consumer.commit()
        except Exception as e:
            logger.warning("Consommateur Kafka relancé : %s", e)
            if consumer:
                consumer.close(autocommit=False)
            time.sleep(5)

def start_saga_consumer(refund):
    threading.Thread(target=_run, args=(refund,), daemon=True).start()