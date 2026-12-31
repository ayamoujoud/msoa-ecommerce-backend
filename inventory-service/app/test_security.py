import os
import time
import unittest
from unittest.mock import patch

import jwt
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from app.security import require_scope

SECRET = "test-only-" * 4
ENV = {"AUTH_JWT_SECRET": SECRET, "INVENTORY_JWT_ISSUER": "test-issuer", "INVENTORY_JWT_AUDIENCE": "inventory"}

def token(**overrides):
    now = int(time.time())
    claims = {"sub": "test", "iat": now, "exp": now + 60, "iss": "test-issuer", "aud": "inventory", "scope": "inventory:read"}
    claims.update(overrides)
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=jwt.encode(claims, SECRET, algorithm="HS256"))

class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, ENV, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.verify = require_scope("inventory:read")

    def assert_status(self, status, credentials):
        with self.assertRaises(HTTPException) as error:
            self.verify(credentials)
        self.assertEqual(error.exception.status_code, status)

    def test_allowed(self):
        self.assertEqual(self.verify(token())["sub"], "test")

    def test_rejections(self):
        self.assert_status(401, None)
        self.assert_status(401, token(exp=int(time.time()) - 1))
        self.assert_status(401, token(aud="other"))
        self.assert_status(401, token(iss="other"))
        self.assert_status(403, token(scope="inventory:reserve"))
        self.assert_status(401, HTTPAuthorizationCredentials(scheme="Bearer", credentials="invalid"))

    def test_missing_config(self):
        with patch.dict(os.environ, {"AUTH_JWT_SECRET": ""}):
            self.assert_status(503, token())
