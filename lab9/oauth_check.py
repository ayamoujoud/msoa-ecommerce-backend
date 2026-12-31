"""Read-only OAuth checks via the team gateway. Never print tokens."""
import base64
import json
import os
from urllib.error import HTTPError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

gateway = os.getenv("GATEWAY_URL", "http://127.0.0.1:8080").rstrip("/")
url = urlparse(gateway)
if url.scheme != "https" and url.hostname not in {"localhost", "127.0.0.1"}:
    raise ValueError("Use HTTPS outside loopback")
client = os.environ["INVENTORY_CLIENT_ID"]
secret = os.environ["INVENTORY_CLIENT_SECRET"]
basic = base64.b64encode(f"{client}:{secret}".encode()).decode()


def expect(request, status):
    try:
        response = urlopen(request, timeout=20)
    except HTTPError as exc:
        response = exc
    with response:
        print(request.method if hasattr(request, "method") else request.get_method(), response.status)
        assert response.status == status
        return json.load(response)


def issue(scope, status):
    data = urlencode({"grant_type": "client_credentials", "scope": scope}).encode()
    return expect(Request(gateway + "/auth/oauth/token", data,
                          {"Authorization": "Basic " + basic}), status)


assert issue("inventory:reserve", 400)["error"] == "invalid_scope"
token = issue("inventory:read", 200)["access_token"]
headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
product = int(os.getenv("PRODUCT_ID", "1"))
endpoint = f"{gateway}/inventory/api/inventory/{product}"
stock = expect(Request(endpoint, headers=headers), 200)["stock"]
# Invalid quantity prevents a write even if the scope guard regresses.
expect(Request(endpoint, b'{"stock":-1}', headers, method="PUT"), 403)
print("Read-only partner access verified")
