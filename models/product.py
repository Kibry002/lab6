from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import List, Optional
import re

from pydantic import field_validator, model_validator
from sqlmodel import Field, Relationship, SQLModel


ALLOWED_BRANDS = {
    "hp": "HP",
    "hewlett packard": "HP",
    "dell": "Dell",
    "lenovo": "Lenovo",
    "apple": "Apple",
    "samsung": "Samsung",
    "intel": "Intel",
    "amd": "AMD",
    "corsair": "Corsair",
    "logitech": "Logitech",
    "other": "Other",
}

CATEGORY_ABBREVIATIONS = {
    "LAP": "Laptops",
    "MON": "Monitors",
    "STO": "Storage",
    "PRO": "Processors",
    "MEM": "Memory",
    "KEY": "Keyboards",
    "MOU": "Mice",
    "ACC": "Accessories",
}

MAX_STOCK = 5000
MIN_PRICE = Decimal("100")
MAX_PRICE = Decimal("500000")


def validate_product_name(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("Name is required")
    if not value[0].isupper():
        raise ValueError("Name must start with a capital letter")
    if re.search(r"[^a-zA-Z0-9\s-]", value):
        raise ValueError("Name cannot contain special characters")
    if not re.search(r"[a-zA-Z0-9]+", value):
        raise ValueError("Name must contain at least one word")
    return value


def standardize_brand(value: str) -> str:
    normalized = value.strip().casefold()
    if normalized not in ALLOWED_BRANDS:
        allowed = ", ".join(ALLOWED_BRANDS.values())
        raise ValueError(f"Brand must be one of: {allowed}")
    return ALLOWED_BRANDS[normalized]


def standardize_category(value: str) -> str:
    normalized = value.strip().casefold()
    for category in CATEGORY_ABBREVIATIONS.values():
        if normalized == category.casefold():
            return category
    allowed = ", ".join(CATEGORY_ABBREVIATIONS.values())
    raise ValueError(f"Category must be one of: {allowed}")


def validate_price_value(value: float) -> float:
    try:
        decimal_value = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Price must be a valid number") from exc

    if not decimal_value.is_finite():
        raise ValueError("Price must be a valid number")

    exponent = decimal_value.as_tuple().exponent
    if not isinstance(exponent, int):
        raise ValueError("Price must be a valid number")
    if exponent < -2:
        raise ValueError("Price must have at most 2 decimal places")
    if decimal_value < MIN_PRICE:
        raise ValueError("Price must be at least 100 KSh")
    if decimal_value > MAX_PRICE:
        raise ValueError("Price cannot exceed 500,000 KSh")
    return float(decimal_value.quantize(Decimal("0.01")))


def validate_sku_value(value: str) -> str:
    value = value.strip().upper()
    if not re.fullmatch(r"^[A-Z]{3,4}-[A-Z]{2,4}-[0-9]{4}$", value):
        raise ValueError("SKU must follow the format CAT-BRAND-XXXX")

    category_code = value.split("-", 1)[0]
    if category_code not in CATEGORY_ABBREVIATIONS:
        allowed = ", ".join(CATEGORY_ABBREVIATIONS.keys())
        raise ValueError(f"SKU category code must be one of: {allowed}")
    return value


def validate_email_value(value: str) -> str:
    value = value.strip().lower()
    if not re.fullmatch(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", value):
        raise ValueError("Email must be a valid email address")
    return value


def validate_phone_value(value: str) -> str:
    value = value.strip()
    if not re.fullmatch(r"^\+?[0-9\s-]{7,20}$", value):
        raise ValueError("Phone must contain 7 to 20 digits and may include +, spaces, or hyphens")
    return value


class Supplier(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(unique=True, index=True, min_length=2, max_length=100)
    contact_person: str = Field(min_length=2, max_length=100)
    email: str = Field(unique=True, index=True, max_length=120)
    phone: str = Field(max_length=30)
    is_active: bool = True

    products: List["Product"] = Relationship(back_populates="supplier")


class Product(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, min_length=2, max_length=100)
    description: str = Field(min_length=20, max_length=500)
    brand: str = Field(index=True, max_length=50)
    category: str = Field(index=True, max_length=50)
    price: float = Field(gt=0)
    stock: int = Field(ge=0, le=MAX_STOCK)
    warranty_months: int = Field(ge=0, le=36)
    sku: str = Field(unique=True, index=True, max_length=20)
    supplier_id: Optional[int] = Field(default=None, foreign_key="supplier.id")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    supplier: Optional[Supplier] = Relationship(back_populates="products")


class ProductCreate(SQLModel):
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(min_length=20, max_length=500)
    brand: str
    category: str
    price: float = Field(gt=0)
    stock: int = Field(ge=0, le=MAX_STOCK)
    warranty_months: int = Field(ge=0, le=36)
    sku: str
    supplier_id: Optional[int] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return validate_product_name(value)

    @field_validator("brand")
    @classmethod
    def validate_brand(cls, value: str) -> str:
        return standardize_brand(value)

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        return standardize_category(value)

    @field_validator("price")
    @classmethod
    def validate_price(cls, value: float) -> float:
        return validate_price_value(value)

    @field_validator("sku")
    @classmethod
    def validate_sku(cls, value: str) -> str:
        return validate_sku_value(value)

    @model_validator(mode="after")
    def validate_warranty_for_price(self) -> "ProductCreate":
        if self.price > 50000 and self.warranty_months < 12:
            raise ValueError("Products over 50,000 KSh must have at least 12 months warranty")
        return self


class ProductUpdate(SQLModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    description: Optional[str] = Field(None, min_length=20, max_length=500)
    brand: Optional[str] = None
    category: Optional[str] = None
    price: Optional[float] = Field(None, gt=0)
    stock: Optional[int] = Field(None, ge=0, le=MAX_STOCK)
    warranty_months: Optional[int] = Field(None, ge=0, le=36)
    sku: Optional[str] = None
    supplier_id: Optional[int] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: Optional[str]) -> Optional[str]:
        return validate_product_name(value) if value is not None else value

    @field_validator("brand")
    @classmethod
    def validate_brand(cls, value: Optional[str]) -> Optional[str]:
        return standardize_brand(value) if value is not None else value

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: Optional[str]) -> Optional[str]:
        return standardize_category(value) if value is not None else value

    @field_validator("price")
    @classmethod
    def validate_price(cls, value: Optional[float]) -> Optional[float]:
        return validate_price_value(value) if value is not None else value

    @field_validator("sku")
    @classmethod
    def validate_sku(cls, value: Optional[str]) -> Optional[str]:
        return validate_sku_value(value) if value is not None else value


class SupplierCreate(SQLModel):
    name: str = Field(min_length=2, max_length=100)
    contact_person: str = Field(min_length=2, max_length=100)
    email: str = Field(max_length=120)
    phone: str = Field(max_length=30)
    is_active: bool = True

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return validate_email_value(value)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        return validate_phone_value(value)


class StockAdjustment(SQLModel):
    product_id: int = Field(gt=0)
    quantity_to_add: int = Field(gt=0)














