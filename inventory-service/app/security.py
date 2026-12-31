import os

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
bearer = HTTPBearer(auto_error=False)

def require_scope(required: str):
    def verify(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
        if credentials is None:
            raise HTTPException(401, "Missing bearer token", headers={"WWW-Authenticate": "Bearer"})
        secret = os.getenv("AUTH_JWT_SECRET", "")
        issuer, audience = os.getenv("INVENTORY_JWT_ISSUER"), os.getenv("INVENTORY_JWT_AUDIENCE")
        if len(secret) < 32 or not issuer or not audience:
            raise HTTPException(503, "JWT verification not configured")
        try:
            claims = jwt.decode(credentials.credentials, secret, algorithms=["HS256"], issuer=issuer, audience=audience, options={"require": ["sub", "iat", "exp", "iss", "aud"]})
        except jwt.InvalidTokenError:
            raise HTTPException(401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
        scope = claims.get("scope", "")
        if not isinstance(scope, str) or required not in scope.split():
            raise HTTPException(403, "Insufficient scope")
        return claims
    return verify
