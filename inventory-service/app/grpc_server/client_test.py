"""Manual Orders-side probe. Mount only the client's certificate directory."""
import os
from pathlib import Path

import grpc
from app.grpc_server import inventory_pb2, inventory_pb2_grpc


def connect(directory, address):
    tls = Path(directory)
    credentials = grpc.ssl_channel_credentials(
        (tls / "ca.crt").read_bytes(),
        (tls / "tls.key").read_bytes(),
        (tls / "tls.crt").read_bytes(),
    )
    return grpc.secure_channel(address, credentials)


if __name__ == "__main__":
    with connect(os.environ["ORDERS_TLS_DIR"], os.getenv("INVENTORY_GRPC_ADDR", "localhost:50051")) as channel:
        stub = inventory_pb2_grpc.InventoryServiceStub(channel)
        print(stub.CheckStock(inventory_pb2.StockRequest(product_id=1, quantity=3), timeout=5))
