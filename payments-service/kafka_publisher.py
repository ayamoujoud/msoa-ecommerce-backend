import json
import logging
import os
import uuid
from datetime import datetime, timezone

from kafka import KafkaProducer

logger = logging.getLogger("payments.kafka")

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_PAYMENTS_TOPIC", "payments-events")

_producer = None


def get_producer() -> KafkaProducer:
    """Un seul producteur Kafka réutilisé par toutes les requêtes (créé à la demande)."""
    global _producer
    if _producer is None:
        _producer = KafkaProducer(
            bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
            key_serializer=lambda k: k.encode("utf-8") if k else None,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            acks="all",
            retries=3,
            request_timeout_ms=5000,
            max_block_ms=5000,
        )
    return _producer


def publish_payment_event(event_type: str, payment: dict) -> None:
    """Publie un événement de paiement dans Kafka, APRÈS le commit PostgreSQL.

    `payment` est le dictionnaire renvoyé par l'API (row_to_dict).
    Si Kafka est indisponible, on journalise l'erreur : le paiement reste valide
    et l'API ne doit jamais échouer à cause du tableau de bord."""
    global _producer
    event = {
        "eventId": f"evt-{uuid.uuid4().hex[:8]}",
        "eventType": event_type,
        "source": "payments",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "data": {
            "paymentId": payment["id"],
            "orderId": payment["orderId"],
            "userId": payment["userId"],
            "amount": payment["amount"],
            "method": payment["method"],
            "status": payment["status"],
            "createdAt": payment["createdAt"],
        },
    }
    try:
        producer = get_producer()
        # clé = orderId : tous les événements d'une commande vont dans la même
        # partition, donc ils sont lus dans l'ordre où ils ont été publiés
        producer.send(KAFKA_TOPIC, key=payment["orderId"], value=event).get(timeout=5)
        producer.flush(timeout=5)
        logger.info("Événement %s publié (commande %s)", event_type, payment["orderId"])
    except Exception as e:
        logger.warning(
            "Échec publication Kafka %s (commande %s) : %s", event_type, payment["orderId"], e
        )
        _producer = None  # on recréera le producteur au prochain événement