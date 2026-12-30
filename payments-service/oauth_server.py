import os
import secrets
import time
from urllib.parse import parse_qs

import jwt
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

CLIENT_ID = "accountant-app"
CLIENT_SECRET = os.environ["ACCOUNTANT_CLIENT_SECRET"]
SIGNING_KEY = os.environ["OAUTH_JWT_SECRET"]
SCOPE = "payments:read"

app = FastAPI(title="OAuth Server")
basic = HTTPBasic()

def error(status: int, code: str):
    return JSONResponse(status_code=status, content={"error": code})

@app.post("/oauth/token")
async def token(request: Request, client: HTTPBasicCredentials = Depends(basic)):
    id_ok = secrets.compare_digest(client.username.encode(), CLIENT_ID.encode())
    secret_ok = secrets.compare_digest(client.password.encode(), CLIENT_SECRET.encode())
    if not (id_ok and secret_ok):
        return error(401, "invalid_client")
    form = parse_qs((await request.body()).decode())
    if form.get("grant_type", [""])[0] != "client_credentials":
        return error(400, "unsupported_grant_type")
    if form.get("scope", [SCOPE])[0] != SCOPE:
        return error(400, "invalid_scope")
    now = int(time.time())
    claims = {"iss": "oauth-server", "sub": CLIENT_ID, "aud": "payments-api",
              "scope": SCOPE, "iat": now, "exp": now + 900}
    return {"access_token": jwt.encode(claims, SIGNING_KEY, algorithm="HS256"),
            "token_type": "Bearer", "expires_in": 900, "scope": SCOPE}