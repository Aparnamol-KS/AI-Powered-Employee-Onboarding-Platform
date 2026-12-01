import os
from collections.abc import Generator
from pathlib import Path

from dotenv import load_dotenv
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)


class Base(DeclarativeBase):
    pass

database_url = os.getenv("DATABASE_URL")
engine: Engine | None = (
    create_engine(database_url, pool_pre_ping=True) if database_url else None
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db() -> Generator[Session, None, None]:
    if engine is None:
        raise HTTPException(
            status_code=503,
            detail="Database is not configured. Set DATABASE_URL.",
        )

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
