import asyncio
import logging
import os
import time
import uuid
from datetime import datetime, timezone

import httpx
import psycopg
from psycopg.rows import dict_row
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

# >>> JWT
from auth import get_current_user, require_roles, require_payments_read

# >>> RABBITMQ
from rabbitmq_publisher import publish_shipment_requested

# >>> KAFKA
from kafka_publisher import publish_payment_event

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("payments")

# ---------- Configuration ----------
ORDERS_URL = os.getenv("ORDERS_URL", "http://localhost:8084")
DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://payments:payments_pwd@localhost:5433/payments_db"
)

# "CARD_DECLINED" sert uniquement à tester un paiement refusé
ALLOWED_METHODS = {"CARD", "PAYPAL", "CASH_ON_DELIVERY", "CARD_DECLINED"}

# Statuts de commande qui autorisent un paiement (à aligner avec l'équipe Orders)
PAYABLE_STATUSES = set(
    os.getenv("PAYABLE_STATUSES", "PENDING,CREATED,PENDING_PAYMENT").split(",")
)

app = FastAPI(title="Payments Service", version="2.3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- Gestion des erreurs (format JSON uniforme) ----------
class ApiError(Exception):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.message, "message": exc.message},
    )


# >>> JWT : même format JSON pour les erreurs 401 / 403
@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.detail, "message": exc.detail},
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    logger.exception("Unexpected error")
    return JSONResponse(
        status_code=500,
        content={"error": "Internal server error", "message": "Internal server error"},
    )


# ---------- Base de données PostgreSQL (propre au service Payments) ----------
def get_conn() -> psycopg.Connection:
    """Nouvelle connexion ; `with get_conn() as conn` valide (commit) à la sortie
    du bloc, ou annule (rollback) en cas d'exception."""
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


SCHEMA_SQL = [
    """
    CREATE TABLE IF NOT EXISTS payments (
        id         TEXT PRIMARY KEY,
        order_id   TEXT          NOT NULL,
        user_id    TEXT,
        amount     NUMERIC(12,2) NOT NULL CHECK (amount >= 0),
        method     TEXT          NOT NULL,
        status     TEXT          NOT NULL
                   CHECK (status IN ('SUCCESS', 'FAILED', 'PENDING', 'REFUNDED')),
        created_at TIMESTAMPTZ   NOT NULL
    )
    """,
    # Garantit qu'une commande n'a qu'un seul paiement réussi
    """
    CREATE UNIQUE INDEX IF NOT EXISTS ux_one_success_per_order
    ON payments (order_id) WHERE status = 'SUCCESS'
    """,
    "CREATE INDEX IF NOT EXISTS ix_payments_order ON payments (order_id)",
    "CREATE INDEX IF NOT EXISTS ix_payments_user ON payments (user_id)",
]


def init_db(retries: int = 20, delay: float = 2.0):
    """Crée le schéma si besoin. Réessaie tant que PostgreSQL démarre, et
    utilise un verrou consultatif pour que plusieurs réplicas qui démarrent
    en même temps ne se marchent pas dessus."""
    for attempt in range(1, retries + 1):
        try:
            with get_conn() as conn:
                conn.execute("SELECT pg_advisory_xact_lock(827364)")
                for statement in SCHEMA_SQL:
                    conn.execute(statement)
            logger.info("Base PostgreSQL prête")
            return
        except psycopg.OperationalError as e:
            logger.warning(
                "PostgreSQL indisponible (tentative %s/%s) : %s", attempt, retries, e
            )
            time.sleep(delay)
    raise RuntimeError("Impossible de se connecter à PostgreSQL")


init_db()


def row_to_dict(row: dict) -> dict:
    return {
        "id": row["id"],
        "orderId": row["order_id"],
        "userId": row["user_id"],
        "amount": float(row["amount"]),
        "method": row["method"],
        "status": row["status"],
        "createdAt": row["created_at"].astimezone(timezone.utc).isoformat(),
    }


# ---------- Modèles ----------
class PaymentRequest(BaseModel):
    orderId: str
    method: str


# ---------- Communication avec Orders (service Supplier) ----------
async def fetch_order(order_id: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{ORDERS_URL}/api/orders/{order_id}")
    except httpx.RequestError:
        raise ApiError(503, "Orders service unavailable")
    if resp.status_code == 404:
        raise ApiError(404, f"Order {order_id} not found")
    if resp.status_code != 200:
        raise ApiError(502, "Unexpected response from Orders service")
    return resp.json()


async def mark_order_paid(order_id: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.patch(
                f"{ORDERS_URL}/api/orders/{order_id}/status",
                json={"status": "PAID"},
            )
        return resp.status_code in (200, 204)
    except httpx.RequestError:
        return False


# >>> RABBITMQ
def extract_address(order: dict) -> str:
    """Récupère l'adresse de livraison dans la commande (le nom du champ
    dépend du service Orders : on essaie plusieurs possibilités)."""
    raw = (
        order.get("shippingAddress")
        or order.get("shipping_address")
        or order.get("address")
        or order.get("deliveryAddress")
    )
    if isinstance(raw, dict):
        parts = [raw.get(k) for k in ("street", "city", "postalCode", "country")]
        raw = ", ".join(str(p) for p in parts if p)
    return str(raw) if raw else "Address not provided"


# >>> RABBITMQ
async def notify_shipping(order_id: str, order: dict) -> None:
    """Publie ShipmentRequested. Le paiement reste valide même si RabbitMQ
    est indisponible : on journalise l'erreur sans faire échouer la requête."""
    try:
        # pika est bloquant : on l'exécute dans un thread
        message_id = await asyncio.to_thread(
            publish_shipment_requested, order_id, extract_address(order)
        )
        logger.info("ShipmentRequested envoyé pour la commande %s (%s)", order_id, message_id)
    except Exception as e:
        logger.error("Échec publication ShipmentRequested (commande %s) : %s", order_id, e)


# >>> KAFKA
async def publish_event(event_type: str, payment: dict) -> None:
    """Publie l'événement dans un thread (kafka-python est bloquant)."""
    await asyncio.to_thread(publish_payment_event, event_type, payment)


# ---------- Endpoints ----------
@app.get("/health")
def health():
    return {"status": "UP", "service": "payments"}


@app.get("/api/payments")
def list_payments(
    userId: str | None = None,
    user: dict = Depends(require_payments_read),
):
    # JWT : un client ne peut lister que SES paiements, un admin peut tout voir
    if user["role"] == "CUSTOMER":
        if userId and userId != user["sub"]:
            raise ApiError(403, "Access denied")
        userId = user["sub"]
    with get_conn() as conn:
        if userId:
            rows = conn.execute(
                "SELECT * FROM payments WHERE user_id = %s ORDER BY created_at DESC",
                (userId,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM payments ORDER BY created_at DESC"
            ).fetchall()
    return [row_to_dict(r) for r in rows]


@app.get("/api/payments/order/{order_id}")
def get_payment_by_order(
    order_id: str,
    user: dict = Depends(require_payments_read),
):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM payments WHERE order_id = %s ORDER BY created_at DESC LIMIT 1",
            (order_id,),
        ).fetchone()
    if row is None:
        raise ApiError(404, f"No payment found for order {order_id}")
    if user["role"] == "CUSTOMER" and row["user_id"] != user["sub"]:
        raise ApiError(403, "Access denied")
    return row_to_dict(row)


# JWT : seul un ADMIN peut appeler cet endpoint en HTTP. La fonction reste appelable
# directement par la Saga Kafka (saga_consumer.py), qui n'a pas de JWT.
@app.post(
    "/api/payments/order/{order_id}/refund",
    dependencies=[Depends(require_roles("ADMIN"))],
)
def refund_payment(order_id: str):
    """Transaction compensatoire de la Saga : rembourse le paiement réussi d'une
    commande (SUCCESS -> REFUNDED). Idempotente : rappeler cet endpoint sur une
    commande déjà remboursée renvoie simplement le paiement remboursé."""
    with get_conn() as conn:
        row = conn.execute(
            """
            UPDATE payments SET status = 'REFUNDED'
            WHERE order_id = %s AND status = 'SUCCESS'
            RETURNING *
            """,
            (order_id,),
        ).fetchone()
        refunded_now = row is not None
        if row is None:
            row = conn.execute(
                "SELECT * FROM payments WHERE order_id = %s AND status = 'REFUNDED' "
                "ORDER BY created_at DESC LIMIT 1",
                (order_id,),
            ).fetchone()
    if row is None:
        raise ApiError(404, f"No successful payment to refund for order {order_id}")
    logger.info("Paiement %s remboursé (commande %s)", row["id"], order_id)
    payment = row_to_dict(row)
    # >>> KAFKA : un seul événement par remboursement (pas de doublon si on rappelle l'endpoint)
    if refunded_now:
        publish_payment_event("PaymentRefunded", payment)
    return payment


@app.post("/api/payments", status_code=201)
async def create_payment(
    body: PaymentRequest,
    user: dict = Depends(require_roles("CUSTOMER", "ADMIN")),
):
    method = body.method.upper().strip()
    if method not in ALLOWED_METHODS:
        raise ApiError(400, f"Invalid payment method: {body.method}")

    # 1) Vérifier la commande auprès de Orders (source de vérité)
    order = await fetch_order(body.orderId)

    # JWT : un client ne peut payer que sa propre commande
    if user["role"] != "ADMIN" and str(order.get("userId")) != user["sub"]:
        raise ApiError(403, "Access denied")

    # 2) Pas de double paiement
    with get_conn() as conn:
        already_paid = conn.execute(
            "SELECT 1 FROM payments WHERE order_id = %s AND status = 'SUCCESS'",
            (body.orderId,),
        ).fetchone()
    if already_paid:
        raise ApiError(409, "Order already paid")

    # 3) La commande doit être dans un état payable
    order_status = str(order.get("status", "")).upper()
    if order_status not in PAYABLE_STATUSES:
        raise ApiError(409, f"Order cannot be paid (status: {order_status})")

    amount = order.get("total")
    if amount is None or amount <= 0:
        raise ApiError(409, "Order has an invalid total")

    # 4) Simulation du paiement
    status = "FAILED" if method == "CARD_DECLINED" else "SUCCESS"

    payment_id = f"pay-{uuid.uuid4().hex[:12]}"
    created_at = datetime.now(timezone.utc)
    user_id = order.get("userId")
    user_id = str(user_id) if user_id is not None else None

    try:
        with get_conn() as conn:
            conn.execute(
                """
                INSERT INTO payments (id, order_id, user_id, amount, method, status, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (payment_id, body.orderId, user_id, amount, method, status, created_at),
            )
    except psycopg.errors.UniqueViolation:
        # L'index unique partiel (un seul SUCCESS par commande) protège aussi
        # contre deux requêtes simultanées, même avec plusieurs réplicas.
        raise ApiError(409, "Order already paid")

    # 5) Si succès, informer Orders -> statut PAID
    if status == "SUCCESS":
        ok = await mark_order_paid(body.orderId)
        if not ok:
            # Compensation : on annule le paiement pour rester cohérent
            with get_conn() as conn:
                failed_row = conn.execute(
                    "UPDATE payments SET status = 'FAILED' WHERE id = %s RETURNING *",
                    (payment_id,),
                ).fetchone()
            # >>> KAFKA
            await publish_event("PaymentFailed", row_to_dict(failed_row))
            raise ApiError(502, "Could not update order status; payment cancelled")

        # >>> RABBITMQ : 6) paiement confirmé -> demander la préparation de l'expédition
        await notify_shipping(body.orderId, order)

    with get_conn() as conn:
        row = conn.execute("SELECT * FROM payments WHERE id = %s", (payment_id,)).fetchone()
    payment = row_to_dict(row)

    # >>> KAFKA : le paiement est validé en base -> on prévient le tableau de bord
    await publish_event(
        "PaymentSucceeded" if payment["status"] == "SUCCESS" else "PaymentFailed", payment
    )
    return payment


# >>> SAGA : remboursements déclenchés par les événements Kafka (OrderCancelled, ShipmentFailed)
from saga_consumer import start_saga_consumer
start_saga_consumer(refund_payment)