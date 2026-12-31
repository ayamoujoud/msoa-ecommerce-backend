
from concurrent import futures
import grpc
import os
from pathlib import Path
from fastapi import HTTPException
from pydantic import ValidationError

from app.database import SessionLocal
from app.models import Inventory
from app.routes import inventory as inventory_routes
from app.schemas import InventoryRequest

from app.grpc_server import inventory_pb2
from app.grpc_server import inventory_pb2_grpc


class InventoryServicer(inventory_pb2_grpc.InventoryServiceServicer):

    def CheckStock(self, request, context):

        db = SessionLocal()

        try:
            inventory = db.query(Inventory).filter(
                Inventory.product_id == request.product_id
            ).first()

            if not inventory:
                return inventory_pb2.StockResponse(
                    available=False,
                    message="Product inventory not found"
                )

            if inventory.quantity_available < request.quantity:
                return inventory_pb2.StockResponse(
                    available=False,
                    message="Insufficient stock"
                )

            return inventory_pb2.StockResponse(
                available=True,
                message="Stock available"
            )

        finally:
            db.close()


    def Check(self, request, context):
        result = self._apply(request, context, inventory_routes.check_inventory)
        return inventory_pb2.CheckResponse(available=result["available"])

    def Reserve(self, request, context):
        result = self._apply(request, context, inventory_routes.reserve_inventory)
        return inventory_pb2.ActionResponse(**result)

    def Release(self, request, context):
        result = self._apply(request, context, inventory_routes.release_inventory)
        return inventory_pb2.ActionResponse(**result)

    def _apply(self, request, context, operation):
        try:
            items = InventoryRequest(items=[
                {"productId": item.product_id, "quantity": item.quantity}
                for item in request.items
            ])
        except ValidationError:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Invalid inventory items")
        with SessionLocal() as db:
            try:
                return operation(items, db)
            except HTTPException as exc:
                return {"success": False, "message": str(exc.detail)}


def start_server():

    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=10)
    )

    inventory_pb2_grpc.add_InventoryServiceServicer_to_server(
        InventoryServicer(),
        server
    )

    directory = os.getenv("INVENTORY_TLS_DIR")
    if directory:
        tls = Path(directory)
        credentials = grpc.ssl_server_credentials(
            [((tls / "tls.key").read_bytes(), (tls / "tls.crt").read_bytes())],
            root_certificates=(tls / "ca.crt").read_bytes(),
            require_client_auth=True,
        )
        server.add_secure_port("[::]:50051", credentials)
    else:
        return None

    server.start()

    return server


if __name__ == "__main__":
    start_server().wait_for_termination()
