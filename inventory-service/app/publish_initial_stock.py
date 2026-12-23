from app.database import SessionLocal
from app.models import Inventory
from app.kafka_producer import publish_inventory_event


def publish_initial_stock():

    with SessionLocal() as db:

        inventories = db.query(Inventory).all()

        for inventory in inventories:

            event = {
                "productId": inventory.product_id,
                "quantityAvailable": inventory.quantity_available,
                "quantityReserved": inventory.quantity_reserved
            }

            publish_inventory_event(
                "StockSnapshot",
                event
            )

        print(
            f"{len(inventories)} produits traités."
        )


if __name__ == "__main__":
    publish_initial_stock()