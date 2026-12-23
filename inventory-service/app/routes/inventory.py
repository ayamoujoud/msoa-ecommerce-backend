
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Inventory
from app.schemas import InventoryRequest, InventoryItem
from app.kafka_producer import publish_inventory_event

router = APIRouter(
    prefix="/api/inventory",
    tags=["Inventory"]
)


# Regrouper les quantités des produits identiques
def merge_items(items):
    merged = {}

    for item in items:
        product_id = item.productId

        merged[product_id] = (
            merged.get(product_id, 0) + item.quantity
        )

    return [
        InventoryItem(
            productId=product_id,
            quantity=quantity
        )
        for product_id, quantity in sorted(merged.items())
    ]


# Préparer les données des événements Kafka
def prepare_events(inventories):
    return [
        {
            "productId": inventory.product_id,
            "quantityAvailable": inventory.quantity_available,
            "quantityReserved": inventory.quantity_reserved
        }
        for inventory, quantity in inventories
    ]


# 1. Get stock
@router.get("/{productId}")
def get_inventory(
    productId: int,
    db: Session = Depends(get_db)
):
    inventory = db.query(Inventory).filter(
        Inventory.product_id == productId
    ).first()

    if not inventory:
        raise HTTPException(
            404,
            "Product inventory not found"
        )

    return {
        "productId": productId,
        "stock": inventory.quantity_available
    }


# 2. Check availability
@router.post("/check")
def check_inventory(
    data: InventoryRequest,
    db: Session = Depends(get_db)
):
    items = merge_items(data.items)

    for item in items:
        inventory = db.query(Inventory).filter(
            Inventory.product_id == item.productId
        ).first()

        if not inventory or (
            inventory.quantity_available < item.quantity
        ):
            return {"available": False}

    return {"available": True}


# 3. Reserve stock - Transaction locale Saga
@router.post("/reserve")
def reserve_inventory(
    data: InventoryRequest,
    db: Session = Depends(get_db)
):
    try:
        items = merge_items(data.items)
        inventories = []

        # Vérifier et verrouiller les stocks
        for item in items:
            inventory = db.query(Inventory).filter(
                Inventory.product_id == item.productId
            ).with_for_update().first()

            if not inventory:
                raise HTTPException(
                    404,
                    f"Product {item.productId} not found"
                )

            if inventory.quantity_available < item.quantity:
                raise HTTPException(
                    400,
                    f"Insufficient stock for product {item.productId}"
                )

            inventories.append(
                (inventory, item.quantity)
            )

        # Réserver les quantités
        for inventory, quantity in inventories:
            inventory.quantity_available -= quantity
            inventory.quantity_reserved += quantity

        # Préparer les événements
        events = prepare_events(inventories)

        # Valider la transaction PostgreSQL
        db.commit()

    except Exception:
        db.rollback()
        raise

    # Publier après validation PostgreSQL
    for event in events:
        publish_inventory_event(
            "StockReserved",
            event
        )

    return {
        "success": True,
        "message": "Stock reserved successfully"
    }


# 4. Release stock - Compensation Saga
@router.post("/release")
def release_inventory(
    data: InventoryRequest,
    db: Session = Depends(get_db)
):
    try:
        items = merge_items(data.items)
        inventories = []

        # Vérifier et verrouiller les stocks
        for item in items:
            inventory = db.query(Inventory).filter(
                Inventory.product_id == item.productId
            ).with_for_update().first()

            if not inventory:
                raise HTTPException(
                    404,
                    f"Product {item.productId} not found"
                )

            if inventory.quantity_reserved < item.quantity:
                raise HTTPException(
                    400,
                    f"Not enough reserved stock for product {item.productId}"
                )

            inventories.append(
                (inventory, item.quantity)
            )

        # Restaurer les quantités disponibles
        for inventory, quantity in inventories:
            inventory.quantity_reserved -= quantity
            inventory.quantity_available += quantity

        # Préparer les événements
        events = prepare_events(inventories)

        # Valider la compensation PostgreSQL
        db.commit()

    except Exception:
        db.rollback()
        raise

    # Publier après validation PostgreSQL
    for event in events:
        publish_inventory_event(
            "StockReleased",
            event
        )

    return {
        "success": True,
        "message": "Stock released successfully"
    }
