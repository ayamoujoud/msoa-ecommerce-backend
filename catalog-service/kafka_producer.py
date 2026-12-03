
import os
import json
import uuid
from datetime import datetime, timezone

from kafka import KafkaProducer

KAFKA_BROKER = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
TOPIC = "ecommerce.events"


def publish_product_consulted(product_id):
    """Publie un événement ProductConsulted dans Kafka.

    Lève une exception si la publication échoue : l'endpoint
    POST /products/{id}/consultations renvoie alors un 503.
    """
    producer = KafkaProducer(
        bootstrap_servers=KAFKA_BROKER,
        key_serializer=lambda k: str(k).encode("utf-8"),
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        request_timeout_ms=5000,
        max_block_ms=5000,
    )
    try:
        event = {
            "eventId": str(uuid.uuid4()),
            "eventType": "ProductConsulted",
            "source": "catalog",
            "productId": product_id,
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        future = producer.send(TOPIC, key=product_id, value=event)
        future.get(timeout=5)
        producer.flush()
    finally:
        producer.close()
