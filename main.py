from datetime import datetime
from typing import List, Optional
import logging

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from database.session import create_db_and_tables, get_session
from models.product import (
    MAX_STOCK,
    MIN_PRICE,
    Product,
    ProductCreate,
    ProductUpdate,
    StockAdjustment,
    Supplier,
    SupplierCreate,
    standardize_brand,
    standardize_category,
)


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="TechVault Inventory API", version="2.0.0")


@app.on_event("startup")
def on_startup() -> None:
    create_db_and_tables()


def error_response(
    request: Request,
    status_code: int,
    message: str,
    errors: Optional[list] = None,
) -> JSONResponse:
    content = {
        "success": False,
        "status_code": status_code,
        "message": message,
        "timestamp": datetime.utcnow().isoformat(),
        "path": request.url.path,
    }
    if errors is not None:
        content["errors"] = errors
    return JSONResponse(status_code=status_code, content=content)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    logger.warning("HTTP exception on %s: %s", request.url.path, exc.detail)
    if isinstance(exc.detail, dict):
        message = str(exc.detail.get("message", "Request failed"))
        extra_errors = [
            {"field": key, "message": value, "type": "http_error"}
            for key, value in exc.detail.items()
            if key != "message"
        ]
        return error_response(request, exc.status_code, message, extra_errors)
    return error_response(request, exc.status_code, str(exc.detail))


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = []
    for error in exc.errors():
        errors.append(
            {
                "field": ".".join(str(location) for location in error["loc"]),
                "message": error["msg"],
                "type": error["type"],
            }
        )

    return error_response(request, 422, "Validation error", errors)


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    logger.error("Integrity error on %s: %s", request.url.path, exc)
    message = "Duplicate entry or constraint violation"
    detail = str(getattr(exc, "orig", exc)).lower()
    if "sku" in detail:
        message = "A product with this SKU already exists"
    elif "supplier.email" in detail or "email" in detail:
        message = "A supplier with this email already exists"
    elif "supplier.name" in detail:
        message = "A supplier with this name already exists"
    return error_response(request, 409, message)


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled exception on %s", request.url.path)
    return error_response(request, 500, "An internal error occurred")


# SUPPLIER CRUD


@app.post("/suppliers", response_model=Supplier, status_code=201)
def create_supplier(
    supplier: SupplierCreate, session: Session = Depends(get_session)
) -> Supplier:
    existing_name = session.exec(
        select(Supplier).where(Supplier.name == supplier.name)
    ).first()
    if existing_name:
        raise HTTPException(400, "Supplier already exists")

    existing_email = session.exec(
        select(Supplier).where(Supplier.email == supplier.email)
    ).first()
    if existing_email:
        raise HTTPException(400, "Supplier email already exists")

    db_supplier = Supplier(**supplier.model_dump())
    session.add(db_supplier)
    session.commit()
    session.refresh(db_supplier)
    return db_supplier


@app.get("/suppliers", response_model=List[Supplier])
def list_suppliers(
    active_only: bool = False, session: Session = Depends(get_session)
) -> List[Supplier]:
    query = select(Supplier)
    if active_only:
        query = query.where(Supplier.is_active == True)
    return list(session.exec(query).all())


@app.get("/suppliers/{supplier_id}", response_model=Supplier)
def get_supplier(supplier_id: int, session: Session = Depends(get_session)) -> Supplier:
    supplier = session.get(Supplier, supplier_id)
    if not supplier:
        raise HTTPException(404, "Supplier not found")
    return supplier


# ============================================================
# PRODUCT CRUD
# ============================================================


def validate_supplier_exists(
    supplier_id: Optional[int], session: Session
) -> Optional[Supplier]:
    if supplier_id is None:
        return None

    supplier = session.get(Supplier, supplier_id)
    if not supplier:
        raise HTTPException(404, "Supplier not found")
    if not supplier.is_active:
        raise HTTPException(400, "Supplier is not active")
    return supplier


def validate_product_warranty(product: Product) -> None:
    if product.price > 50000 and product.warranty_months < 12:
        raise HTTPException(
            400, "Products over 50,000 KSh must have at least 12 months warranty"
        )


@app.post("/products", response_model=Product, status_code=201)
def create_product(
    product: ProductCreate, session: Session = Depends(get_session)
) -> Product:
    validate_supplier_exists(product.supplier_id, session)

    existing = session.exec(select(Product).where(Product.sku == product.sku)).first()
    if existing:
        raise HTTPException(400, "Product SKU already exists")

    db_product = Product(**product.model_dump())
    session.add(db_product)
    session.commit()
    session.refresh(db_product)
    return db_product


@app.get("/products", response_model=List[Product])
def list_products(
    skip: int = 0,
    limit: int = 10,
    category: Optional[str] = None,
    brand: Optional[str] = None,
    supplier_id: Optional[int] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    in_stock: Optional[bool] = None,
    session: Session = Depends(get_session),
) -> List[Product]:
    query = select(Product)

    if category is not None:
        query = query.where(Product.category == standardize_category(category))
    if brand is not None:
        query = query.where(Product.brand == standardize_brand(brand))
    if supplier_id is not None:
        query = query.where(Product.supplier_id == supplier_id)
    if min_price is not None:
        query = query.where(Product.price >= min_price)
    if max_price is not None:
        query = query.where(Product.price <= max_price)
    if in_stock is not None:
        query = query.where(Product.stock > 0 if in_stock else Product.stock == 0)

    return list(session.exec(query.offset(skip).limit(limit)).all())


@app.get("/products/search", response_model=List[Product])
def search_products(q: str, session: Session = Depends(get_session)) -> List[Product]:
    query = select(Product).where(
        col(Product.name).contains(q) | col(Product.description).contains(q)
    )
    return list(session.exec(query).all())


@app.patch("/products/bulk-update")
def bulk_update_price(
    category: str,
    discount_percent: float,
    session: Session = Depends(get_session),
) -> dict:
    if discount_percent <= 0 or discount_percent > 100:
        raise HTTPException(400, "Discount percent must be greater than 0 and at most 100")

    standardized_category = standardize_category(category)
    products = list(
        session.exec(
            select(Product).where(Product.category == standardized_category)
        ).all()
    )
    if not products:
        raise HTTPException(404, "No products found in this category")

    blocked_products = []
    updates = []
    for product in products:
        new_price = round(product.price * (1 - discount_percent / 100), 2)
        if new_price < float(MIN_PRICE):
            blocked_products.append(
                {
                    "id": product.id,
                    "name": product.name,
                    "current_price": product.price,
                    "new_price": new_price,
                }
            )
        updates.append((product, new_price))

    if blocked_products:
        raise HTTPException(
            400,
            {
                "message": "Discount would reduce some products below the minimum price",
                "minimum_price": float(MIN_PRICE),
                "blocked_products": blocked_products,
            },
        )

    changed_products = []
    for product, new_price in updates:
        old_price = product.price
        product.price = new_price
        product.updated_at = datetime.utcnow()
        changed_products.append(
            {
                "id": product.id,
                "name": product.name,
                "old_price": old_price,
                "new_price": new_price,
            }
        )

    session.commit()
    logger.info(
        "Applied %.2f%% discount to %d %s products",
        discount_percent,
        len(changed_products),
        standardized_category,
    )
    return {
        "success": True,
        "category": standardized_category,
        "discount_percent": discount_percent,
        "updated_count": len(changed_products),
        "products": changed_products,
    }


@app.patch("/products/adjust-stock")
def adjust_stock(
    adjustments: List[StockAdjustment],
    session: Session = Depends(get_session),
) -> dict:
    successful_updates = []
    failed_updates = []

    for adjustment in adjustments:
        product = session.get(Product, adjustment.product_id)
        if not product:
            failed_updates.append(
                {
                    "product_id": adjustment.product_id,
                    "reason": "Product not found",
                }
            )
            continue

        new_stock = product.stock + adjustment.quantity_to_add
        if new_stock > MAX_STOCK:
            failed_updates.append(
                {
                    "product_id": adjustment.product_id,
                    "name": product.name,
                    "current_stock": product.stock,
                    "quantity_to_add": adjustment.quantity_to_add,
                    "reason": f"Stock cannot exceed {MAX_STOCK}",
                }
            )
            continue

        old_stock = product.stock
        product.stock = new_stock
        product.updated_at = datetime.utcnow()
        successful_updates.append(
            {
                "product_id": product.id,
                "name": product.name,
                "old_stock": old_stock,
                "new_stock": new_stock,
            }
        )

    session.commit()
    logger.info(
        "Stock adjustment completed: %d succeeded, %d failed",
        len(successful_updates),
        len(failed_updates),
    )
    return {
        "success": True,
        "updated_count": len(successful_updates),
        "failed_count": len(failed_updates),
        "successful_updates": successful_updates,
        "failed_updates": failed_updates,
    }


@app.get("/products/{product_id}", response_model=Product)
def get_product(product_id: int, session: Session = Depends(get_session)) -> Product:
    product = session.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Product not found")
    return product


@app.patch("/products/{product_id}", response_model=Product)
def update_product(
    product_id: int,
    product_update: ProductUpdate,
    session: Session = Depends(get_session),
) -> Product:
    product = session.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Product not found")

    update_data = product_update.model_dump(exclude_unset=True)
    if "supplier_id" in update_data:
        validate_supplier_exists(update_data["supplier_id"], session)

    for key, value in update_data.items():
        setattr(product, key, value)

    validate_product_warranty(product)
    product.updated_at = datetime.utcnow()
    session.commit()
    session.refresh(product)
    return product


@app.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: int, session: Session = Depends(get_session)) -> None:
    product = session.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Product not found")

    session.delete(product)
    session.commit()
    return None
