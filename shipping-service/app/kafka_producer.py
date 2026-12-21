import json
import logging
import os
from datetime import datetime, timezone
from uuid import uuid4
from kafka import KafkaProducer

logger = logging.getLogger("shipping.kafka")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
KAFKA_TOPIC = os.getenv("KAFKA_SHIPPING_TOPIC", "shipping-events")

_producer = None


def get_producer():
    global _producer
    if _producer is None:
        _producer = KafkaProducer(
            bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
            retries=3,
        )
    return _producer


def publish_shipping_event(event_type: str, shipment):
    """Publie un événement métier dans Kafka après un commit PostgreSQL réussi."""
    event = {
        "eventId": f"evt-{uuid4().hex[:8]}",
        "eventType": event_type,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": {
            "shipmentId": shipment.id,
            "orderId": shipment.orderId,
            "name": shipment.name,
            "address": shipment.address,
            "city": shipment.city,
            "trackingNumber": shipment.trackingNumber,
            "status": shipment.status,
            "createdAt": shipment.createdAt.isoformat() if shipment.createdAt else None,
            "updatedAt": shipment.updatedAt.isoformat() if shipment.updatedAt else None,
        },
    }

    try:
        producer = get_producer()
        producer.send(KAFKA_TOPIC, key=shipment.orderId, value=event)
        producer.flush(timeout=5)
        logger.info(
            "Published Kafka event %s to %s (orderId=%s, status=%s)",
            event_type, KAFKA_TOPIC, shipment.orderId, shipment.status
        )
    except Exception as error:
        logger.warning(
            "Failed to publish Kafka event %s (orderId=%s): %s",
            event_type, shipment.orderId, error
        )