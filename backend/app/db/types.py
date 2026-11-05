"""Portable vector storage: pgvector on PostgreSQL, JSON everywhere else."""

from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, TypeDecorator
from sqlalchemy.types import UserDefinedType

MEMORY_EMBEDDING_DIMENSIONS = 384


class _PgVector(UserDefinedType[list[float]]):
    """Minimal pgvector column type without requiring the pgvector package."""

    cache_ok = True

    def __init__(self, dimensions: int = MEMORY_EMBEDDING_DIMENSIONS) -> None:
        self.dimensions = dimensions

    def get_col_spec(self, **kw: Any) -> str:
        return f"vector({self.dimensions})"


class VectorType(TypeDecorator[list[float]]):
    """Store embeddings as ``vector(N)`` on PostgreSQL and JSON elsewhere.

    SQLite tests keep using JSON so the suite never needs the pgvector
    extension. PostgreSQL gets a real ``vector`` column that can be indexed
    with pgvector's HNSW/IVFFlat operators.
    """

    impl = JSON
    cache_ok = True

    def __init__(self, dimensions: int = MEMORY_EMBEDDING_DIMENSIONS) -> None:
        super().__init__()
        self.dimensions = dimensions

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(_PgVector(self.dimensions))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        vector = [float(component) for component in value]
        if dialect.name == "postgresql":
            return "[" + ",".join(f"{component:.7f}" for component in vector) + "]"
        return vector

    def process_result_value(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            inner = value.strip().removeprefix("[").removesuffix("]")
            return [float(part) for part in inner.split(",") if part.strip()]
        return [float(component) for component in value]
