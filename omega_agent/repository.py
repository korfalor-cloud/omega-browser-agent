"""
Repository Pattern for Omega Browser Agent

Provides a generic repository with CRUD operations, query filtering,
pagination, sorting, aggregation, and caching integration.
"""

import json
import logging
import time
from datetime import datetime
from typing import Any, Dict, Generic, List, Optional, Tuple, Type, TypeVar

from .database import Database, QueryBuilder
from .models import BaseModel

logger = logging.getLogger(__name__)

T = TypeVar('T', bound=BaseModel)


class CacheBackend:
    """Simple in-memory cache with TTL support."""

    def __init__(self, default_ttl: int = 300, max_size: int = 1000):
        self._store: Dict[str, Tuple[Any, float]] = {}
        self._default_ttl = default_ttl
        self._max_size = max_size
        self._hits = 0
        self._misses = 0

    def get(self, key: str) -> Optional[Any]:
        if key in self._store:
            value, expires = self._store[key]
            if expires > time.time():
                self._hits += 1
                return value
            else:
                del self._store[key]
        self._misses += 1
        return None

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        if len(self._store) >= self._max_size:
            self._evict()
        expires = time.time() + (ttl if ttl is not None else self._default_ttl)
        self._store[key] = (value, expires)

    def delete(self, key: str) -> None:
        self._store.pop(key, None)

    def invalidate_pattern(self, prefix: str) -> int:
        keys_to_delete = [k for k in self._store if k.startswith(prefix)]
        for k in keys_to_delete:
            del self._store[k]
        return len(keys_to_delete)

    def clear(self) -> None:
        self._store.clear()

    def _evict(self) -> None:
        now = time.time()
        expired = [k for k, (_, exp) in self._store.items() if exp <= now]
        for k in expired:
            del self._store[k]
        if len(self._store) >= self._max_size:
            oldest = min(self._store.items(), key=lambda x: x[1][1])
            del self._store[oldest[0]]

    @property
    def stats(self) -> Dict[str, int]:
        return {
            'size': len(self._store),
            'hits': self._hits,
            'misses': self._misses,
            'hit_rate': round(self._hits / max(self._hits + self._misses, 1), 3),
        }


class QueryFilter:
    """Represents a filter condition for repository queries."""

    def __init__(self, column: str, operator: str, value: Any):
        self.column = column
        self.operator = operator
        self.value = value

    @staticmethod
    def eq(column: str, value: Any) -> 'QueryFilter':
        return QueryFilter(column, '=', value)

    @staticmethod
    def ne(column: str, value: Any) -> 'QueryFilter':
        return QueryFilter(column, '!=', value)

    @staticmethod
    def gt(column: str, value: Any) -> 'QueryFilter':
        return QueryFilter(column, '>', value)

    @staticmethod
    def gte(column: str, value: Any) -> 'QueryFilter':
        return QueryFilter(column, '>=', value)

    @staticmethod
    def lt(column: str, value: Any) -> 'QueryFilter':
        return QueryFilter(column, '<', value)

    @staticmethod
    def lte(column: str, value: Any) -> 'QueryFilter':
        return QueryFilter(column, '<=', value)

    @staticmethod
    def like(column: str, pattern: str) -> 'QueryFilter':
        return QueryFilter(column, 'LIKE', pattern)

    @staticmethod
    def in_list(column: str, values: List[Any]) -> 'QueryFilter':
        return QueryFilter(column, 'IN', values)

    @staticmethod
    def is_null(column: str) -> 'QueryFilter':
        return QueryFilter(column, 'IS NULL', None)

    @staticmethod
    def is_not_null(column: str) -> 'QueryFilter':
        return QueryFilter(column, 'IS NOT NULL', None)

    @staticmethod
    def between(column: str, low: Any, high: Any) -> 'QueryFilter':
        return QueryFilter(column, 'BETWEEN', (low, high))


class SortOrder:
    """Represents a sort specification."""

    def __init__(self, column: str, direction: str = 'ASC'):
        self.column = column
        self.direction = direction.upper()

    @staticmethod
    def asc(column: str) -> 'SortOrder':
        return SortOrder(column, 'ASC')

    @staticmethod
    def desc(column: str) -> 'SortOrder':
        return SortOrder(column, 'DESC')


class PaginatedResult:
    """Result container with pagination metadata."""

    def __init__(
        self,
        items: List[BaseModel],
        total: int,
        page: int,
        page_size: int,
    ):
        self.items = items
        self.total = total
        self.page = page
        self.page_size = page_size

    @property
    def total_pages(self) -> int:
        return max(1, (self.total + self.page_size - 1) // self.page_size)

    @property
    def has_next(self) -> bool:
        return self.page < self.total_pages

    @property
    def has_previous(self) -> bool:
        return self.page > 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            'items': [item.to_dict() for item in self.items],
            'total': self.total,
            'page': self.page,
            'page_size': self.page_size,
            'total_pages': self.total_pages,
            'has_next': self.has_next,
            'has_previous': self.has_previous,
        }


# ─── Repository ───────────────────────────────────────────────────────────────


class Repository(Generic[T]):
    """
    Generic repository for CRUD operations with caching, filtering,
    pagination, sorting, and aggregation support.
    """

    def __init__(
        self,
        db: Database,
        model_class: Type[T],
        cache: Optional[CacheBackend] = None,
        cache_ttl: int = 300,
    ):
        self._db = db
        self._model_class = model_class
        self._table = model_class._table_name
        self._cache = cache
        self._cache_ttl = cache_ttl
        self._fields = list(model_class._fields.keys())

    @property
    def model_class(self) -> Type[T]:
        return self._model_class

    # ── CRUD ──

    def create(self, instance: T) -> T:
        """Insert a new record."""
        errors = instance.validate()
        if errors:
            raise ValueError(f"Validation failed: {', '.join(errors)}")

        data = instance.to_dict()
        # Remove auto-increment id if None
        if data.get('id') is None:
            data.pop('id', None)

        placeholders = ', '.join(['?'] * len(data))
        columns = ', '.join(data.keys())
        sql = f"INSERT INTO {self._table} ({columns}) VALUES ({placeholders})"

        self._db.execute(sql, list(data.values()))

        # Set the generated id
        last_id = self._db.last_insert_id()
        if last_id is not None:
            instance._data['id'] = last_id

        self._invalidate_cache()
        return instance

    def get_by_id(self, record_id: int) -> Optional[T]:
        """Get a single record by ID."""
        cache_key = f"{self._table}:id:{record_id}"
        cached = self._get_from_cache(cache_key)
        if cached is not None:
            return cached

        sql = f"SELECT * FROM {self._table} WHERE id = ?"
        row = self._db.fetch_one(sql, [record_id])
        if row is None:
            return None

        instance = self._model_class.from_dict(row)
        self._set_cache(cache_key, instance)
        return instance

    def get_by_uuid(self, uuid: str) -> Optional[T]:
        """Get a single record by UUID."""
        cache_key = f"{self._table}:uuid:{uuid}"
        cached = self._get_from_cache(cache_key)
        if cached is not None:
            return cached

        sql = f"SELECT * FROM {self._table} WHERE uuid = ?"
        row = self._db.fetch_one(sql, [uuid])
        if row is None:
            return None

        instance = self._model_class.from_dict(row)
        self._set_cache(cache_key, instance)
        return instance

    def update(self, instance: T) -> T:
        """Update an existing record."""
        if instance.id is None:
            raise ValueError("Cannot update a record without an id")

        errors = instance.validate()
        if errors:
            raise ValueError(f"Validation failed: {', '.join(errors)}")

        data = instance.to_dict()
        data.pop('id', None)

        set_parts = ', '.join([f"{col} = ?" for col in data.keys()])
        sql = f"UPDATE {self._table} SET {set_parts} WHERE id = ?"

        values = list(data.values()) + [instance.id]
        self._db.execute(sql, values)

        self._invalidate_cache()
        return instance

    def delete(self, record_id: int) -> bool:
        """Delete a record by ID."""
        sql = f"DELETE FROM {self._table} WHERE id = ?"
        self._db.execute(sql, [record_id])
        self._invalidate_cache()
        return True

    def delete_by_uuid(self, uuid: str) -> bool:
        """Delete a record by UUID."""
        sql = f"DELETE FROM {self._table} WHERE uuid = ?"
        self._db.execute(sql, [uuid])
        self._invalidate_cache()
        return True

    def count(self, filters: Optional[List[QueryFilter]] = None) -> int:
        """Count records with optional filtering."""
        qb = self._db.table(self._table)
        if filters:
            for f in filters:
                qb = self._apply_filter(qb, f)
        sql, params = qb.count().build()
        result = self._db.fetch_one(sql, params)
        return result['cnt'] if result else 0

    def exists(self, record_id: int) -> bool:
        """Check if a record exists."""
        sql = f"SELECT 1 FROM {self._table} WHERE id = ? LIMIT 1"
        return self._db.fetch_one(sql, [record_id]) is not None

    # ── Query ──

    def find(
        self,
        filters: Optional[List[QueryFilter]] = None,
        sort: Optional[List[SortOrder]] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        columns: Optional[List[str]] = None,
    ) -> List[T]:
        """Find records with filtering, sorting, and limiting."""
        qb = self._db.table(self._table)

        if columns:
            qb = qb.select(*columns)

        if filters:
            for f in filters:
                qb = self._apply_filter(qb, f)

        if sort:
            for s in sort:
                qb = qb.order(s.column, s.direction)

        if limit is not None:
            qb = qb.limit(limit)

        if offset is not None:
            qb = qb.offset(offset)

        sql, params = qb.build()
        rows = self._db.fetch_all(sql, params)
        return [self._model_class.from_dict(row) for row in rows]

    def find_one(self, filters: List[QueryFilter]) -> Optional[T]:
        """Find a single record matching filters."""
        results = self.find(filters=filters, limit=1)
        return results[0] if results else None

    def find_all(self) -> List[T]:
        """Get all records."""
        return self.find()

    # ── Pagination ──

    def paginate(
        self,
        page: int = 1,
        page_size: int = 20,
        filters: Optional[List[QueryFilter]] = None,
        sort: Optional[List[SortOrder]] = None,
        columns: Optional[List[str]] = None,
    ) -> PaginatedResult:
        """Get a paginated result set."""
        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 20
        if page_size > 1000:
            page_size = 1000

        total = self.count(filters=filters)
        offset = (page - 1) * page_size

        items = self.find(
            filters=filters,
            sort=sort,
            limit=page_size,
            offset=offset,
            columns=columns,
        )

        return PaginatedResult(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )

    # ── Aggregation ──

    def aggregate(
        self,
        agg_func: str,
        column: str,
        filters: Optional[List[QueryFilter]] = None,
        group_by: Optional[List[str]] = None,
        alias: Optional[str] = None,
    ) -> Any:
        """Run an aggregation query (SUM, AVG, MIN, MAX, COUNT)."""
        qb = self._db.table(self._table)
        qb = qb.aggregate(agg_func, column, alias)

        if filters:
            for f in filters:
                qb = self._apply_filter(qb, f)

        if group_by:
            qb = qb.group(*group_by)

        sql, params = qb.build()

        if group_by:
            return self._db.fetch_all(sql, params)
        else:
            result = self._db.fetch_one(sql, params)
            if result:
                return list(result.values())[0]
            return None

    def sum(self, column: str, filters: Optional[List[QueryFilter]] = None) -> Optional[float]:
        return self.aggregate('SUM', column, filters)

    def avg(self, column: str, filters: Optional[List[QueryFilter]] = None) -> Optional[float]:
        return self.aggregate('AVG', column, filters)

    def min(self, column: str, filters: Optional[List[QueryFilter]] = None) -> Optional[Any]:
        return self.aggregate('MIN', column, filters)

    def max(self, column: str, filters: Optional[List[QueryFilter]] = None) -> Optional[Any]:
        return self.aggregate('MAX', column, filters)

    def group_aggregate(
        self,
        group_by: List[str],
        aggregates: List[Tuple[str, str, Optional[str]]],
        filters: Optional[List[QueryFilter]] = None,
        sort: Optional[List[SortOrder]] = None,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Run a grouped aggregation query.

        Args:
            group_by: Columns to group by.
            aggregates: List of (function, column, alias) tuples.
            filters: Optional filter conditions.
            sort: Optional sort order.
            limit: Optional row limit.
        """
        qb = self._db.table(self._table)
        qb = qb.select(*group_by)

        for func, col, alias in aggregates:
            qb = qb.aggregate(func, col, alias)

        qb = qb.group(*group_by)

        if filters:
            for f in filters:
                qb = self._apply_filter(qb, f)

        if sort:
            for s in sort:
                qb = qb.order(s.column, s.direction)

        if limit:
            qb = qb.limit(limit)

        sql, params = qb.build()
        return self._db.fetch_all(sql, params)

    # ── Bulk Operations ──

    def bulk_create(self, instances: List[T]) -> int:
        """Create multiple records at once."""
        if not instances:
            return 0

        sample_data = instances[0].to_dict()
        if sample_data.get('id') is None:
            sample_data.pop('id', None)

        columns = list(sample_data.keys())
        placeholders = ', '.join(['?'] * len(columns))
        col_str = ', '.join(columns)
        sql = f"INSERT INTO {self._table} ({col_str}) VALUES ({placeholders})"

        params_list = []
        for instance in instances:
            data = instance.to_dict()
            if 'id' in data and data['id'] is None:
                del data['id']
            params_list.append([data[c] for c in columns])

        self._db.executemany(sql, params_list)
        self._invalidate_cache()
        return len(instances)

    def bulk_update(self, instances: List[T]) -> int:
        """Update multiple records at once."""
        count = 0
        for instance in instances:
            self.update(instance)
            count += 1
        return count

    def bulk_delete(self, ids: List[int]) -> int:
        """Delete multiple records by ID."""
        if not ids:
            return 0
        placeholders = ', '.join(['?'] * len(ids))
        sql = f"DELETE FROM {self._table} WHERE id IN ({placeholders})"
        self._db.execute(sql, ids)
        self._invalidate_cache()
        return len(ids)

    # ── Raw Query ──

    def raw_query(self, sql: str, params: Optional[List[Any]] = None) -> List[Dict[str, Any]]:
        """Execute a raw SQL query and return results."""
        return self._db.fetch_all(sql, params)

    # ── Helpers ──

    def _apply_filter(self, qb: QueryBuilder, f: QueryFilter) -> QueryBuilder:
        if f.operator == 'IN':
            return qb.where_in(f.column, f.value)
        elif f.operator == 'IS NULL':
            return qb.where_null(f.column)
        elif f.operator == 'IS NOT NULL':
            return qb.where_not_null(f.column)
        elif f.operator == 'BETWEEN':
            return qb.where_between(f.column, f.value[0], f.value[1])
        elif f.operator == 'LIKE':
            return qb.where_like(f.column, f.value)
        else:
            return qb.where(f.column, f.operator, f.value)

    def _get_from_cache(self, key: str) -> Optional[T]:
        if self._cache is None:
            return None
        data = self._cache.get(key)
        if data is not None:
            return self._model_class.from_dict(data)
        return None

    def _set_cache(self, key: str, instance: T) -> None:
        if self._cache is not None:
            self._cache.set(key, instance.to_dict(), self._cache_ttl)

    def _invalidate_cache(self) -> None:
        if self._cache is not None:
            self._cache.invalidate_pattern(f"{self._table}:")

    def create_table(self) -> None:
        """Create the table for this repository's model."""
        sql = self._model_class.get_create_table_sql()
        self._db.execute(sql)
        for idx_sql in self._model_class.get_indexes_sql():
            self._db.execute(idx_sql)
        for uniq_sql in self._model_class.get_unique_constraints_sql():
            self._db.execute(uniq_sql)


# ─── Typed Repository Factories ───────────────────────────────────────────────


class RepositoryRegistry:
    """Registry of repositories with shared cache and database."""

    def __init__(self, db: Database, cache_ttl: int = 300, cache_max_size: int = 5000):
        self._db = db
        self._cache = CacheBackend(default_ttl=cache_ttl, max_size=cache_max_size)
        self._repositories: Dict[str, Repository] = {}

    def get(self, model_class: Type[T]) -> Repository[T]:
        """Get or create a repository for a model class."""
        name = model_class._table_name
        if name not in self._repositories:
            self._repositories[name] = Repository(
                db=self._db,
                model_class=model_class,
                cache=self._cache,
            )
        return self._repositories[name]

    def create_all_tables(self, models: List[Type[BaseModel]]) -> None:
        """Create tables for all provided models."""
        for model in models:
            repo = self.get(model)
            repo.create_table()
            logger.info(f"Created table: {model._table_name}")

    def clear_all_caches(self) -> None:
        """Clear all repository caches."""
        self._cache.clear()

    @property
    def cache_stats(self) -> Dict[str, Any]:
        return self._cache.stats
