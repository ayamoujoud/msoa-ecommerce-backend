from sqlalchemy import Column, String, DateTime
from sqlalchemy.sql import func
from pydantic import BaseModel, ConfigDict
from .database import Base
from datetime import datetime


# Modèle de la base de données
class Shipment(Base):
    __tablename__ = "shipments"

    id = Column("id", String, primary_key=True, index=True)
    orderId = Column("order_id", String, unique=True, nullable=False, index=True)

    name = Column("recipient_name", String, nullable=False)
    address = Column("address", String, nullable=False)
    city = Column("city", String, nullable=False)

    trackingNumber = Column("tracking_number", String, unique=True, nullable=False)
    status = Column("status", String, nullable=False, default="PREPARING")

    createdAt = Column("created_at", DateTime(timezone=True), server_default=func.now())
    updatedAt = Column(
        "updated_at",
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )


# Structure de l'adresse reçue depuis React
class AddressSchema(BaseModel):
    name: str
    address: str
    city: str


# Requête de création
class ShipmentCreate(BaseModel):
    orderId: str
    address: AddressSchema


# Requête de modification du statut
class ShipmentStatusUpdate(BaseModel):
    status: str


# Structure de la réponse
class ShipmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    orderId: str
    name: str
    address: str
    city: str
    trackingNumber: str
    status: str
    createdAt: datetime
    updatedAt: datetime