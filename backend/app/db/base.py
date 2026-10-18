"""SQLAlchemy declarative base for application-owned tables."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class used by the application models and isolated test database."""
