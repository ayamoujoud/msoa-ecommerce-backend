from contextlib import asynccontextmanager


from fastapi import FastAPI
from app.database import engine, Base
from app import models
from app.grpc_server.server import start_server
from app.routes.inventory import router as inventory_router
from fastapi.middleware.cors import CORSMiddleware

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    grpc_server = start_server()
    try:
        yield
    finally:
        grpc_server.stop(grace=5).wait()


app = FastAPI(
    lifespan=lifespan,
    title="Inventory Service",
    description="Microservice de gestion des stocks",
    version="1.0.0"
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Enregistrement des routes
app.include_router(inventory_router)


@app.get("/")
def home():
    return {
        "message": "Inventory Service is running!"
    }
