
import json
import os
import uuid
import logging

from datetime import datetime, timezone
from kafka import KafkaProducer

logger = logging.getLogger("inventory.kafka")

KAFKA_BOOTSTRAP_SERVERS = os.getenv(
    "KAFKA_BOOTSTRAP_SERVERS",
    "kafka:9092"
)

KAFKA_TOPIC = "inventory-events"

producer = None


def get_producer():
    global producer

    if producer is None:
        producer = KafkaProducer(
            bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
            key_serializer=lambda key: str(key).encode("utf-8"),
            value_serializer=lambda value: json.dumps(
                value
            ).encode("utf-8"),
            acks="all",
            retries=3,
            max_block_ms=5000,
            request_timeout_ms=5000
        )

    return producer


def publish_inventory_event(event_type, data):
    global producer

    event = {
        "eventId": str(uuid.uuid4()),
        "eventType": event_type,
        "source": "inventory",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": data
    }

    try:
        kafka_producer = get_producer()

        kafka_producer.send(
            KAFKA_TOPIC,
            key=data["productId"],
            value=event
        ).get(timeout=10)

        logger.info(
            "Event published: %s",
            event_type
        )

    except Exception as e:
        logger.warning(
            "Kafka publication failed: %s",
            e
        )
        producer = None
