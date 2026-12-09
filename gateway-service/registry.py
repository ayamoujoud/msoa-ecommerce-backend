import json
import os
import threading

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

router = APIRouter()

# Registry en mémoire : nom logique -> adresse réseau
_registry = json.loads(os.getenv("INITIAL_SERVICE_ADDRESSES", "{}"))
_lock = threading.Lock()


class Registration(BaseModel):
    name: str = ""
    address: str = ""


def get_address(name: str):
    """Pour la résolution dynamique (Aya) : renvoie l'adresse, ou None si le service n'est pas enregistré."""
    with _lock:
        return _registry.get(name)


def error(status: int, code: str, message: str):
    return JSONResponse(status_code=status, content={"error": code, "message": message})


@router.post("/registry/register")
def register(reg: Registration):
    name = reg.name.strip()
    address = reg.address.strip().rstrip("/")
    if not name or not address.startswith("http"):
        return error(400, "bad_request", "name et address (http://...) sont obligatoires")
    with _lock:
        existed = name in _registry
        _registry[name] = address
    return JSONResponse(
        status_code=200 if existed else 201,
        content={
            "message": f"Service '{name}' {'mis à jour' if existed else 'enregistré'}",
            "name": name,
            "address": address,
        },
    )


@router.get("/registry/services")
def list_services():
    with _lock:
        return dict(_registry)


@router.get("/registry/services/{name}")
def get_service(name: str):
    address = get_address(name)
    if address is None:
        return error(404, "not_found", f"Service '{name}' non enregistré")
    return {"name": name, "address": address}


@router.delete("/registry/services/{name}")
def unregister(name: str):
    with _lock:
        removed = _registry.pop(name, None)
    if removed is None:
        return error(404, "not_found", f"Service '{name}' non enregistré")
    return {"message": f"Service '{name}' supprimé du registry"}