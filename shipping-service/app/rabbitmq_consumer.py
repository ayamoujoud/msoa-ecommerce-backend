import json
import logging
import os
import time
import uuid
import pika

from sqlalchemy.exc import IntegrityError

from .database import SessionLocal
from .models import Shipment
from .kafka_producer import publish_shipping_event


# CONFIGURATION LOGGING
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("shipping.rabbitmq")


# CONFIGURATION RABBITMQ
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "localhost")
RABBITMQ_PORT = int(os.getenv("RABBITMQ_PORT", "5672"))
RABBITMQ_USER = os.getenv("RABBITMQ_USER", "guest")
RABBITMQ_PASS = os.getenv("RABBITMQ_PASS", "guest")

QUEUE_NAME = os.getenv("SHIPPING_QUEUE", "shipping_requests")
SAGA_EVENTS_QUEUE = os.getenv("SAGA_EVENTS_QUEUE", "saga_events")


def publish_event(channel, event_type, saga_id, order_id, operation_id=None, data=None):
    """Publie un événement Saga au format JSON commun dans RabbitMQ."""
    event = {
        "eventId": f"evt-{uuid.uuid4().hex[:8]}",
        "eventType": event_type,
        "sagaId": saga_id,
        "orderId": str(order_id),
        "operationId": operation_id or f"op-{uuid.uuid4().hex[:8]}",
        "data": data or {}
    }

    channel.queue_declare(queue=SAGA_EVENTS_QUEUE, durable=True)
    channel.basic_publish(
        exchange="",
        routing_key=SAGA_EVENTS_QUEUE,
        body=json.dumps(event).encode("utf-8"),
        properties=pika.BasicProperties(
            delivery_mode=2,  # Message persistant
            content_type="application/json",
            message_id=event["eventId"]
        )
    )
    logger.info("Published Saga event: %s (sagaId=%s, orderId=%s)", event_type, saga_id, order_id)


def extract_address(address):
    if not isinstance(address, str) or not address.strip():
        raise ValueError("Invalid shipment address")

    address = address.strip()
    parts = [part.strip() for part in address.split(",")]
    city = parts[0] if parts else address

    return {
        "name": "Client",
        "address": address,
        "city": city
    }


def handle_schedule_shipment(channel, message):
    """Transaction locale (Forward) : créer l'expédition dans PostgreSQL."""
    saga_id = message.get("sagaId", f"saga-{uuid.uuid4().hex[:8]}")
    order_id = message.get("orderId")
    operation_id = message.get("operationId")
    data = message.get("data", {})
    address = message.get("address") or data.get("address", "Casablanca, Morocco")

    if order_id is None or str(order_id).strip() == "":
        raise ValueError("Missing orderId")
    order_id = str(order_id).strip()

    # Flag de test optionnel (Step 4 du handout : simuler un échec d'expédition)
    if data.get("simulateShippingFailure") or message.get("simulateShippingFailure"):
        logger.warning("Simulated shipping failure for order %s (sagaId=%s)", order_id, saga_id)
        publish_event(
            channel, "ShipmentFailed", saga_id, order_id, operation_id,
            {"reason": "Simulated shipping scheduling failure"}
        )
        return

    address_data = extract_address(address)
    db = SessionLocal()
    try:
        existing = db.query(Shipment).filter(Shipment.orderId == order_id).first()
        if existing:
            logger.info("Shipment already exists for order %s. Duplicate ignored (idempotent).", order_id)
            publish_event(
                channel, "ShipmentScheduled", saga_id, order_id, operation_id,
                {"shipmentId": existing.id, "trackingNumber": existing.trackingNumber}
            )
            return

        shipment = Shipment(
            id=str(uuid.uuid4()),
            orderId=order_id,
            name=address_data["name"],
            address=address_data["address"],
            city=address_data["city"],
            trackingNumber=f"MSOA-{uuid.uuid4().hex[:8].upper()}",
            status="PREPARING"
        )
        db.add(shipment)
        db.commit()  # Enregistrement dans PostgreSQL
        db.refresh(shipment)

        # Publication vers Kafka (CQRS / Read Model)
        publish_shipping_event("ShipmentCreated", shipment)

        logger.info("Shipment created in PostgreSQL! Order ID: %s, Tracking: %s", shipment.orderId, shipment.trackingNumber)

        # Publier l'événement Saga uniquement APRÈS le commit réussi
        publish_event(
            channel, "ShipmentScheduled", saga_id, order_id, operation_id,
            {"shipmentId": shipment.id, "trackingNumber": shipment.trackingNumber}
        )

    except IntegrityError:
        db.rollback()
        existing = db.query(Shipment).filter(Shipment.orderId == order_id).first()
        if existing:
            logger.info("Duplicate order %s detected. Ignoring.", order_id)
            return
        raise
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def handle_cancel_shipment(channel, message):
    """Transaction de compensation : annuler l'expédition dans PostgreSQL."""
    saga_id = message.get("sagaId", f"saga-{uuid.uuid4().hex[:8]}")
    order_id = message.get("orderId")
    operation_id = message.get("operationId")

    if order_id is None or str(order_id).strip() == "":
        raise ValueError("Missing orderId")
    order_id = str(order_id).strip()

    db = SessionLocal()
    try:
        shipment = db.query(Shipment).filter(Shipment.orderId == order_id).first()
        if not shipment:
            logger.info("No shipment found for order %s. Nothing to cancel (idempotent).", order_id)
            publish_event(channel, "ShipmentCancelled", saga_id, order_id, operation_id, {"status": "NOT_FOUND"})
            return

        if shipment.status == "CANCELLED":
            logger.info("Shipment for order %s is already CANCELLED (idempotent).", order_id)
            publish_event(channel, "ShipmentCancelled", saga_id, order_id, operation_id, {"shipmentId": shipment.id})
            return

        shipment.status = "CANCELLED"
        db.commit()  # Mise à jour dans PostgreSQL
        db.refresh(shipment)

        # Publication vers Kafka (CQRS / Read Model)
        publish_shipping_event("ShipmentCancelled", shipment)

        logger.info("Shipment CANCELLED in PostgreSQL for order %s (sagaId=%s)", order_id, saga_id)
        publish_event(channel, "ShipmentCancelled", saga_id, order_id, operation_id, {"shipmentId": shipment.id})

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def process_shipment_message(channel, body):
    message = json.loads(body.decode("utf-8"))
    msg_type = message.get("eventType") or message.get("type")

    if msg_type in ("ShipmentRequested", "PaymentCompleted"):
        handle_schedule_shipment(channel, message)
    elif msg_type in ("OrderCancelled", "CancelShipment"):
        handle_cancel_shipment(channel, message)
    else:
        raise ValueError(f"Unsupported message type: {msg_type}")


def callback(ch, method, properties, body):
    message_id = getattr(properties, "message_id", None)
    logger.info("Message received from RabbitMQ: %s", message_id)

    try:
        process_shipment_message(ch, body)
        ch.basic_ack(delivery_tag=method.delivery_tag)
        logger.info("Message acknowledged successfully: %s", message_id)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
        logger.error("Invalid message: %s", error)
        ch.basic_reject(delivery_tag=method.delivery_tag, requeue=False)
    except Exception as error:
        logger.exception("Shipment processing failed: %s", error)
        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)


def start_consumer():
    credentials = pika.PlainCredentials(RABBITMQ_USER, RABBITMQ_PASS)
    parameters = pika.ConnectionParameters(
        host=RABBITMQ_HOST,
        port=RABBITMQ_PORT,
        credentials=credentials,
        heartbeat=30,
        connection_attempts=3,
        retry_delay=5
    )

    while True:
        connection = None
        try:
            logger.info("Connecting to RabbitMQ at %s:%s...", RABBITMQ_HOST, RABBITMQ_PORT)
            connection = pika.BlockingConnection(parameters)
            channel = connection.channel()

            channel.queue_declare(queue=QUEUE_NAME, durable=True)
            channel.queue_declare(queue=SAGA_EVENTS_QUEUE, durable=True)
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue=QUEUE_NAME, on_message_callback=callback, auto_ack=False)

            logger.info("Connected to RabbitMQ successfully!")
            logger.info("Waiting for messages in: %s", QUEUE_NAME)
            channel.start_consuming()

        except KeyboardInterrupt:
            logger.info("Consumer stopped by user.")
            break
        except Exception as error:
            logger.error("RabbitMQ connection lost or unavailable (%s). Retrying in 5s...", error)
            time.sleep(5)
        finally:
            if connection is not None and connection.is_open:
                connection.close()
            logger.info("RabbitMQ connection closed.")


if __name__ == "__main__":
    start_consumer()