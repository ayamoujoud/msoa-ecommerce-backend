import os
import jwt

from jwt import PyJWKClient
from fastapi import Depends, HTTPException, Security
from fastapi.security import OAuth2AuthorizationCodeBearer

ISSUER = os.getenv(
    "JWT_ISSUER",
    "http://localhost:8090/realms/msoa-shop"
)

AUDIENCE = os.getenv("JWT_AUDIENCE", "catalog-api")

JWKS_URL = os.getenv(
    "JWT_JWKS_URL",
    f"{ISSUER}/protocol/openid-connect/certs"
)

jwks_client = PyJWKClient(JWKS_URL)

oauth2_scheme = OAuth2AuthorizationCodeBearer(
    authorizationUrl=f"{ISSUER}/protocol/openid-connect/auth",
    tokenUrl=f"{ISSUER}/protocol/openid-connect/token",
    scopes={
        "catalog:create": "Create products",
        "catalog:update": "Update owned products"
    }
)


# LAB 9 - Problem 2: JWT Authentication

def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
        signing_key = jwks_client.get_signing_key_from_jwt(token)

        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=AUDIENCE,
            issuer=ISSUER,
            options={
                "require": ["exp", "iat", "iss", "aud", "sub"]
            }
        )

        if payload.get("typ") != "Bearer":
            raise jwt.InvalidTokenError("Invalid token type")

        return payload

    except jwt.PyJWTError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"}
        )


# LAB 9 - Problem 2: Role-based Authorization

def require_roles(*allowed_roles):

    def check_roles(user=Depends(get_current_user)):

        roles = user.get("realm_access", {}).get("roles", [])

        if not any(role in roles for role in allowed_roles):
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions"
            )

        return user

    return check_roles


# LAB 9 - Problem 4: OAuth 2.0 Scopes

def require_scope(scope, *allowed_roles):

    def check_scope(
        user=Security(get_current_user, scopes=[scope])
    ):
        scopes = user.get("scope", "").split()
        roles = user.get("realm_access", {}).get("roles", [])

        if scope not in scopes:
            raise HTTPException(
                status_code=403,
                detail="Insufficient scope"
            )

        if not any(role in roles for role in allowed_roles):
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions"
            )

        return user

    return check_scope