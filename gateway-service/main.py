from fastapi import FastAPI, Request
from fastapi.responses import Response, JSONResponse
import httpx

app = FastAPI(title="E-commerce API Gateway")

from registry import router as registry_router, get_address
app.include_router(registry_router)

# Problem 2 : Service Discovery
# Plus d'adresses en dur : on associe seulement le préfixe d'URL
# au NOM LOGIQUE du service. L'adresse vient du registry.
SERVICE_NAMES = {
    "auth": "auth-service",
    "catalog": "catalog-service",
    "inventory": "inventory-service",
    "orders": "orders-service",
    "payments": "payments-service",
    "payements": "payments-service",   # alias (ancienne faute de frappe)
    "shipping": "shipping-service",
}

def error(status: int, code: str, message: str):
    return JSONResponse(status_code=status, content={"error": code, "message": message})


@app.api_route(
    "/{service}/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
)
@app.api_route(
    "/{service}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
)
async def proxy(service: str, request: Request, path: str = ""):

    service_name = SERVICE_NAMES.get(service)
    if service_name is None:
        return error(404, "not_found", f"Aucune route pour '{service}'")

    # Résolution dynamique via le Service Registry
    address = get_address(service_name)

    # Service non enregistré : 503, sans tenter de forward
    if address is None:
        return error(503, "service_unavailable",
                     f"Service '{service_name}' non enregistré")

    # Construire l'URL du microservice
    url = f"{address.rstrip('/')}/{path.lstrip('/')}"

    # Transférer les headers utiles
    headers = {
        key: value
        for key, value in request.headers.items()
        if key.lower() not in (
            "host",
            "content-length",
            "connection",
            "transfer-encoding"
        )
    }

    async with httpx.AsyncClient(timeout=30) as client:
        try:
            response = await client.request(
                method=request.method,
                url=url,
                params=request.query_params,
                content=await request.body(),
                headers=headers
            )
        except httpx.RequestError:
            return error(503, "service_unavailable",
                         f"Service '{service_name}' injoignable à {address}")

    excluded = {
        "content-length",
        "transfer-encoding",
        "connection",
        "content-encoding"
    }

    response_headers = {
        key: value
        for key, value in response.headers.items()
        if key.lower() not in excluded
    }

    return Response(
        content=response.content,
        status_code=response.status_code,
        headers=response_headers
    )


@app.get("/")
def home():
    return {
        "service": "API Gateway",
        "status": "running"
    }