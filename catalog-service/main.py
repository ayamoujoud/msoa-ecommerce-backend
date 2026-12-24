"""Catalog microservice - FastAPI + PostgreSQL + Kafka + JWT + OAuth2."""

import os
import psycopg
from psycopg.rows import dict_row
from urllib.parse import quote
from html import escape
from decimal import Decimal

from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from kafka_producer import publish_product_consulted
from security import get_current_user, require_roles, require_scope


app = FastAPI(
    title="Catalog Service",
    version="3.0.0",
    swagger_ui_init_oauth={
        "clientId": "catalog-client",
        "usePkceWithAuthorizationCodeGrant": True
    }
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "PUT"],
    allow_headers=["*"],
)


# Images des produits

def image_for(label: str) -> str:
    clean = escape(label)

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="420" viewBox="0 0 640 420">'
        '<rect width="640" height="420" fill="#e7ecf2"/>'
        '<rect x="24" y="24" width="592" height="372" rx="24" fill="#f6f8fb"/>'
        f'<text x="320" y="212" text-anchor="middle" dominant-baseline="middle" '
        f'font-family="Arial,sans-serif" font-weight="700" font-size="35" fill="#52657a">{clean}</text>'
        '</svg>'
    )

    return "data:image/svg+xml;charset=utf-8," + quote(svg, safe="")


# LAB 8 - PostgreSQL

def connect_db():
    return psycopg.connect(
        os.environ["CATALOG_DATABASE_URL"],
        row_factory=dict_row
    )


def as_product(row):
    product = dict(row)
    product["price"] = float(product["price"])

    if not product["image"]:
        product["image"] = image_for(product["name"])

    return product


# LAB 2 - API V1 (Public)

@app.get("/products")
def get_products():
    with connect_db() as conn:
        rows = conn.execute(
            "SELECT id, name, category, price, image, description "
            "FROM products ORDER BY id"
        ).fetchall()

    return [as_product(row) for row in rows]


@app.get("/products/{product_id}")
def get_product(product_id: int):
    with connect_db() as conn:
        row = conn.execute(
            "SELECT id, name, category, price, image, description "
            "FROM products WHERE id = %s",
            (product_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    return as_product(row)


# LAB 3 - API V2 (Public)

def to_v2_product(product):
    product = dict(product)

    product["price"] = {
        "amount": product["price"],
        "currency": "MAD"
    }

    return product


@app.get("/v2/products")
def get_products_v2():
    products = get_products()
    return [to_v2_product(p) for p in products]


@app.get("/v2/products/{product_id}")
def get_product_v2(product_id: int):
    product = get_product(product_id)
    return to_v2_product(product)


# LAB 4 - Kafka Producer
# LAB 9 - Authentication required

@app.post("/products/{product_id}/consultations")
def record_product_consultation(
    product_id: int,
    user=Depends(get_current_user)
):
    get_product(product_id)

    try:
        event = publish_product_consulted(product_id)

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Kafka service unavailable"
        )

    return {
        "message": "Product consultation event published",
        "event": event
    }


# LAB 9 - Problem 2: JWT Authorization

class PriceUpdate(BaseModel):
    price: Decimal = Field(
        ge=0,
        max_digits=12,
        decimal_places=2
    )


@app.patch("/products/{product_id}/price")
def update_product_price(
    product_id: int,
    data: PriceUpdate,
    user=Depends(require_roles("admin"))
):
    with connect_db() as conn:
        row = conn.execute(
            """
            UPDATE products
            SET price = %s
            WHERE id = %s
            RETURNING id, name, category, price, image, description
            """,
            (data.price, product_id)
        ).fetchone()

        if row is None:
            raise HTTPException(
                status_code=404,
                detail="Product not found"
            )

    return as_product(row)


# LAB 9 - Problem 4: OAuth 2.0 Suppliers

class ProductCreate(BaseModel):
    name: str
    category: str
    price: Decimal = Field(
        ge=0,
        max_digits=12,
        decimal_places=2
    )
    description: str = ""
    image: str = ""


class ProductUpdate(BaseModel):
    name: str
    category: str
    description: str = ""
    image: str = ""

    class Config:
        extra = "forbid"


# Create a product

@app.post("/products", status_code=201)
def create_product(
    data: ProductCreate,
    user=Depends(
        require_scope("catalog:create", "supplier", "admin")
    )
):
    with connect_db() as conn:
        row = conn.execute(
            """
            INSERT INTO products
            (name, category, price, description, image, supplier_id)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id, name, category, price, image, description
            """,
            (
                data.name,
                data.category,
                data.price,
                data.description,
                data.image,
                user["sub"]
            )
        ).fetchone()

    return as_product(row)


# Update an owned product

@app.put("/products/{product_id}")
def update_product(
    product_id: int,
    data: ProductUpdate,
    user=Depends(
        require_scope("catalog:update", "supplier", "admin")
    )
):
    roles = user.get("realm_access", {}).get("roles", [])
    is_admin = "admin" in roles

    with connect_db() as conn:

        row = conn.execute(
            """
            UPDATE products
            SET name = %s,
                category = %s,
                description = %s,
                image = %s
            WHERE id = %s
            AND (supplier_id = %s OR %s)
            RETURNING id, name, category, price, image, description
            """,
            (
                data.name,
                data.category,
                data.description,
                data.image,
                product_id,
                user["sub"],
                is_admin
            )
        ).fetchone()

        if row is None:

            exists = conn.execute(
                "SELECT id FROM products WHERE id = %s",
                (product_id,)
            ).fetchone()

            if exists is None:
                raise HTTPException(
                    status_code=404,
                    detail="Product not found"
                )

            raise HTTPException(
                status_code=403,
                detail="You cannot modify this product"
            )

    return as_product(row)