"""Run only in the isolated test project created by verify.ps1."""
import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import grpc
import jwt
from app.grpc_server.client_test import connect
from app.grpc_server.inventory_pb2 import ItemsRequest, Item
from app.grpc_server.inventory_pb2_grpc import InventoryServiceStub

address = "inventory-service:50051"
items = ItemsRequest(items=[Item(product_id=1, quantity=1)])
with connect("/orders", address) as channel:
    assert InventoryServiceStub(channel).Check(items, timeout=5).available
print("Trusted Orders certificate accepted")
ca = Path("/orders/ca.crt").read_bytes()
for label, pair in [
    ("missing", ()),
    ("untrusted", (Path("/foreign/tls.key").read_bytes(), Path("/foreign/tls.crt").read_bytes())),
]:
    with grpc.secure_channel(address, grpc.ssl_channel_credentials(ca, *pair)) as channel:
        try:
            InventoryServiceStub(channel).Check(items, timeout=5)
        except grpc.RpcError as error:
            assert error.code() == grpc.StatusCode.UNAVAILABLE
            print(label, "certificate rejected")
        else:
            raise AssertionError(label)


def call(method, path, status, scope="", body=None):
    headers = {"Content-Type": "application/json"}
    if scope:
        now = int(time.time())
        claims = dict(sub="probe", iss="auth-service", aud="inventory-service",
                      iat=now, exp=now + 120, scope=scope)
        headers["Authorization"] = "Bearer " + jwt.encode(claims, os.environ["AUTH_JWT_SECRET"], algorithm="HS256")
    request = Request("http://inventory-service:8083/api/inventory/" + path,
                      json.dumps(body).encode() if body else None, headers, method=method)
    try:
        response = urlopen(request, timeout=30)
    except HTTPError as error:
        response = error
    with response:
        print(method, path, response.status)
        assert response.status == status
        return json.load(response)


read, write, reserve = "inventory:read", "inventory:write", "inventory:reserve"
payload = {"items": [{"productId": 1, "quantity": 2}]}
call("GET", "1", 401)
call("PUT", "1", 403, read, {"stock": 12})
call("PUT", "1", 422, write, {"stock": -1})
call("POST", "reserve", 403, read + " " + write, payload)
assert call("POST", "check", 200, read, payload)["available"]
call("PUT", "1", 200, write, {"stock": 12})
assert call("GET", "1", 200, read)["stock"] == 12
call("POST", "reserve", 200, reserve, payload)
assert call("GET", "1", 200, read)["stock"] == 10
call("POST", "release", 200, reserve, payload)
assert call("GET", "1", 200, read)["stock"] == 12
