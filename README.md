# TechVault Inventory API

A simple FastAPI API for managing products and suppliers for an electronics store.

## Features

* Manage products (create, read, update, delete)
* Manage suppliers
* Link products to suppliers
* Search products
* Bulk update product prices
* Adjust product stock
* Input validation and error handling
* PostgreSQL database

## Tech Stack

* Python
* FastAPI
* SQLModel
* PostgreSQL
* Docker Compose

## Project Structure

```text
.
├── database/
├── models/
├── pgadmin/
├── docker-compose.yml
├── main.py
└── README.md
```

## Getting Started

Create a virtual environment:

```bash
python -m venv venv
source venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Copy the environment file:

```bash
cp .env.example .env
```

Start PostgreSQL:

```bash
docker compose up -d
```

Run the API:

```bash
uvicorn main:app --reload
```

The API will be available at:

```
http://127.0.0.1:8000
```

Swagger documentation:

```
http://127.0.0.1:8000/docs
```

## API Endpoints

```text
POST   /suppliers
GET    /suppliers
GET    /suppliers/{supplier_id}

POST   /products
GET    /products
GET    /products/search
GET    /products/{product_id}
PATCH  /products/{product_id}
DELETE /products/{product_id}

PATCH  /products/bulk-update
PATCH  /products/adjust-stock
```

## Example Product

```json
{
  "name": "Lenovo Thinkpad T450",
  "description": "2015 Lenovo Thinkpad T450 with 16GB RAM and 256GB SSD.",
  "brand": "Lenovo",
  "category": "Laptops",
  "price": 15000,
  "stock": 25,
  "warranty_months": 12,
  "sku": "LAP-LEN-0001",
  "supplier_id": 1
}
```

## Example Supplier

```json
{
  "name": "Kenya Tech Supplies",
  "contact_person": "Jane Mwangi",
  "email": "jane@kenyatech.co.ke",
  "phone": "+254712345678",
  "is_active": true
}
```

## Validation

* Product names must start with a capital letter.
* SKU must follow the format `CAT-BRAND-XXXX`.
* Price must be between `100` and `500000`.
* Stock cannot be negative.
* Products over `50000` must have at least `12` months of warranty.
* Supplier must exist and be active.
