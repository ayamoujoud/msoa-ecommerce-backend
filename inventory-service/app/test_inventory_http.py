import os
import time
import unittest
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from app.database import get_db
from app.routes.inventory import router
from app.test_security import ENV, token

app = FastAPI()
app.include_router(router)

def reached_db():
    raise HTTPException(418, "Database dependency reached")

app.dependency_overrides[get_db] = reached_db

async def request(method, path, credentials=None):
    headers = [(b"content-type", b"application/json")]
    if credentials is not None: headers.append((b"authorization", ("Bearer " + credentials.credentials).encode()))
    scope = {"type": "http", "http_version": "1.1", "method": method, "path": path}
    scope.update({"headers": headers, "query_string": b"", "scheme": "http"})
    sent = []
    async def receive(): return {"type": "http.request", "body": b'{"items":[{"productId":1,"quantity":1}]}', "more_body": False}
    async def send(message): sent.append(message)
    await app(scope, receive, send)
    return next(m["status"] for m in sent if m["type"] == "http.response.start")

class InventoryHTTPTests(unittest.IsolatedAsyncioTestCase):
    async def test_routes(self):
        read_scope = "inventory:read"
        reserve_scope = "inventory:reserve"
        cases = [("PUT", "/api/inventory/1", "inventory:write", read_scope)]
        cases.append(("GET", "/api/inventory/1", read_scope, reserve_scope))
        cases.append(("POST", "/api/inventory/check", read_scope, reserve_scope))
        cases.append(("POST", "/api/inventory/reserve", reserve_scope, read_scope))
        cases.append(("POST", "/api/inventory/release", reserve_scope, read_scope))
        with patch.dict(os.environ, ENV):
            for method, path, good, wrong in cases:
                with self.subTest(path=path):
                    self.assertEqual(await request(method, path), 401)
                    self.assertEqual(await request(method, path, token(scope=wrong)), 403)
                    self.assertEqual(await request(method, path, token(scope=good, exp=int(time.time())-1)), 401)
                    self.assertEqual(await request(method, path, token(scope=good)), 418)
