import os

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

# Même secret que le service Auth (variable AUTH_JWT_SECRET côté Auth).
# Pas de valeur par défaut : sans secret, le service refuse de démarrer.
JWT_SECRET = os.getenv("JWT_SECRET")
if not JWT_SECRET or len(JWT_SECRET) < 32:
    raise RuntimeError(
        "Configure JWT_SECRET (même valeur que AUTH_JWT_SECRET, 32 caractères minimum)"
    )

JWT_ALGORITHM = "HS256"  # fixé en dur : on n'accepte jamais l'algorithme annoncé par le token
JWT_ISSUER = os.getenv("JWT_ISSUER", "auth-service")

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> dict:
    """Vérifie le JWT localement (signature, expiration, émetteur, claims requis).
    Aucun appel au service Auth : c'est ce qui rend le service indépendant."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = jwt.decode(
            credentials.credentials,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            options={"require": ["exp", "iat", "iss", "sub", "role"]},
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=401,
            detail="Token expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=401,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def require_roles(*allowed_roles: str):
    """Autorisation : le rôle du token doit faire partie des rôles autorisés."""

    def checker(user: dict = Depends(get_current_user)) -> dict:
        if user.get("role") not in allowed_roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user

    return checker