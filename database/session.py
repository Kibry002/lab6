import os
from pathlib import Path

from dotenv import load_dotenv
from sqlmodel import create_engine, Session, SQLModel

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/product_db",
)

engine = create_engine(DATABASE_URL, echo=False)


def create_db_and_tables():
    """Create all tables based on SQLModel metadata."""
    SQLModel.metadata.create_all(engine)


def get_session():
    """FastAPI dependency that yields a DB session."""
    with Session(engine) as session:
        yield session
