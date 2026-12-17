"""Catalog microservice - FastAPI + PostgreSQL + Kafka."""

import os
import psycopg
from psycopg.rows import dict_row
from urllib.parse import quote
from html import escape

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from kafka_producer import publish_product_consulted

app = FastAPI(title="Catalog Service", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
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


# LAB 2 - API V1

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


# LAB 3 - API V2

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

@app.post("/products/{product_id}/consultations")
def record_product_consultation(product_id: int):

    # Verifier l'existence du produit dans PostgreSQL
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