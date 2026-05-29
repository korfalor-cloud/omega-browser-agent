"""
Database Abstraction Layer for Omega Browser Agent

Provides a unified interface for SQLite, PostgreSQL, and MySQL with
connection pooling, query building, transaction support, and migration integration.
"""

import logging
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Type, Union

logger = logging.getLogger(__name__)


# ─── Query Builder ────────────────────────────────────────────────────────────


class QueryBuilder:
    """Fluent SQL query builder."""

    def __init__(self, table: str, dialect: str = 'sqlite'):
        self._table = table
        self._dialect = dialect
        self._columns: List[str] = ['*']
        self._conditions: List[Tuple[str, str, Any]] = []
        self._joins: List[str] = []
        self._order_by: List[Tuple[str, str]] = []
        self._group_by: List[str] = []
        self._having: List[Tuple[str, str, Any]] = []
        self._limit: Optional[int] = None
        self._offset: Optional[int] = None
        self._insert_data: Optional[Dict[str, Any]] = None
        self._update_data: Optional[Dict[str, Any]] = None
        self._is_delete = False
        self._is_count = False
        self._aggregates: List[str] = []
        self._params: List[Any] = []

    def select(self, *columns: str) -> 'QueryBuilder':
        self._columns = list(columns)
        return self

    def where(self, column: str, operator: str, value: Any) -> 'QueryBuilder':
        self._conditions.append((column, operator, value))
        return self

    def where_in(self, column: str, values: List[Any]) -> 'QueryBuilder':
        placeholders = ','.join(['?'] * len(values))
        self._conditions.append((column, f'IN ({placeholders})', values))
        return self

    def where_null(self, column: str) -> 'QueryBuilder':
        self._conditions.append((column, 'IS NULL', None))
        return self

    def where_not_null(self, column: str) -> 'QueryBuilder':
        self._conditions.append((column, 'IS NOT NULL', None))
        return self

    def where_between(self, column: str, low: Any, high: Any) -> 'QueryBuilder':
        self._conditions.append((column, 'BETWEEN ? AND ?', (low, high)))
        return self

    def where_like(self, column: str, pattern: str) -> 'QueryBuilder':
        self._conditions.append((column, 'LIKE ?', pattern))
        return self

    def join(self, table: str, on: str, join_type: str = 'INNER') -> 'QueryBuilder':
        self._joins.append(f"{join_type} JOIN {table} ON {on}")
        return self

    def left_join(self, table: str, on: str) -> 'QueryBuilder':
        return self.join(table, on, 'LEFT')

    def order(self, column: str, direction: str = 'ASC') -> 'QueryBuilder':
        self._order_by.append((column, direction.upper()))
        return self

    def group(self, *columns: str) -> 'QueryBuilder':
        self._group_by.extend(columns)
        return self

    def having(self, column: str, operator: str, value: Any) -> 'QueryBuilder':
        self._having.append((column, operator, value))
        return self

    def limit(self, count: int) -> 'QueryBuilder':
        self._limit = count
        return self

    def offset(self, count: int) -> 'QueryBuilder':
        self._offset = count
        return self

    def count(self) -> 'QueryBuilder':
        self._is_count = True
        return self

    def aggregate(self, func: str, column: str, alias: Optional[str] = None) -> 'QueryBuilder':
        alias = alias or f"{func}_{column}"
        self._aggregates.append(f"{func}({column}) AS {alias}")
        return self

    def insert(self, data: Dict[str, Any]) -> 'QueryBuilder':
        self._insert_data = data
        return self

    def update(self, data: Dict[str, Any]) -> 'QueryBuilder':
        self._update_data = data
        return self

    def delete(self) -> 'QueryBuilder':
        self._is_delete = True
        return self

    def build(self) -> Tuple[str, List[Any]]:
        params: List[Any] = []

        # INSERT
        if self._insert_data:
            columns = ', '.join(self._insert_data.keys())
            placeholders = ', '.join(['?'] * len(self._insert_data))
            sql = f"INSERT INTO {self._table} ({columns}) VALUES ({placeholders})"
            params = list(self._insert_data.values())
            return sql, params

        # UPDATE
        if self._update_data:
            set_parts = []
            for col, val in self._update_data.items():
                set_parts.append(f"{col} = ?")
                params.append(val)
            sql = f"UPDATE {self._table} SET {', '.join(set_parts)}"
            where_clause, where_params = self._build_where()
            if where_clause:
                sql += f" WHERE {where_clause}"
                params.extend(where_params)
            return sql, params

        # DELETE
        if self._is_delete:
            sql = f"DELETE FROM {self._table}"
            where_clause, where_params = self._build_where()
            if where_clause:
                sql += f" WHERE {where_clause}"
                params.extend(where_params)
            return sql, params

        # SELECT
        if self._is_count:
            columns = 'COUNT(*) as cnt'
        elif self._aggregates:
            columns = ', '.join(self._columns + self._aggregates)
        else:
            columns = ', '.join(self._columns)

        sql = f"SELECT {columns} FROM {self._table}"

        for join in self._joins:
            sql += f" {join}"

        where_clause, where_params = self._build_where()
        if where_clause:
            sql += f" WHERE {where_clause}"
            params.extend(where_params)

        if self._group_by:
            sql += f" GROUP BY {', '.join(self._group_by)}"

        if self._having:
            having_parts = []
            for col, op, val in self._having:
                if val is not None:
                    having_parts.append(f"{col} {op} ?")
                    params.append(val)
                else:
                    having_parts.append(f"{col} {op}")
            sql += f" HAVING {' AND '.join(having_parts)}"

        if self._order_by:
            order_parts = [f"{col} {dir}" for col, dir in self._order_by]
            sql += f" ORDER BY {', '.join(order_parts)}"

        if self._limit is not None:
            sql += f" LIMIT ?"
            params.append(self._limit)

        if self._offset is not None:
            sql += f" OFFSET ?"
            params.append(self._offset)

        return sql, params

    def _build_where(self) -> Tuple[str, List[Any]]:
        if not self._conditions:
            return '', []

        parts = []
        params = []
        for col, op, val in self._conditions:
            if val is None and op in ('IS NULL', 'IS NOT NULL'):
                parts.append(f"{col} {op}")
            elif isinstance(val, (list, tuple)):
                parts.append(f"{col} {op}")
                params.extend(val)
            elif 'BETWEEN' in op:
                parts.append(f"{col} {op}")
                params.extend(val)
            else:
                parts.append(f"{col} {op}")
                params.append(val)

        return ' AND '.join(parts), params


# ─── Connection Pool ──────────────────────────────────────────────────────────


class ConnectionPool:
    """Thread-safe connection pool for database connections."""

    def __init__(
        self,
        db_type: str = 'sqlite',
        max_connections: int = 10,
        **kwargs
    ):
        self._db_type = db_type
        self._max_connections = max_connections
        self._kwargs = kwargs
        self._pool: List[Any] = []
        self._in_use: set = set()
        self._lock = threading.Lock()
        self._semaphore = threading.Semaphore(max_connections)
        self._created = 0

    def get_connection(self) -> Any:
        self._semaphore.acquire()
        with self._lock:
            if self._pool:
                conn = self._pool.pop()
                self._in_use.add(id(conn))
                return conn

            conn = self._create_connection()
            self._in_use.add(id(conn))
            self._created += 1
            return conn

    def release_connection(self, conn: Any) -> None:
        with self._lock:
            conn_id = id(conn)
            if conn_id in self._in_use:
                self._in_use.discard(conn_id)
                self._pool.append(conn)
        self._semaphore.release()

    def close_all(self) -> None:
        with self._lock:
            for conn in self._pool:
                try:
                    conn.close()
                except Exception:
                    pass
            self._pool.clear()
            self._in_use.clear()
            self._created = 0

    def _create_connection(self) -> Any:
        if self._db_type == 'sqlite':
            path = self._kwargs.get('path', ':memory:')
            conn = sqlite3.connect(path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            return conn
        elif self._db_type == 'postgresql':
            try:
                import psycopg2
                return psycopg2.connect(
                    host=self._kwargs.get('host', 'localhost'),
                    port=self._kwargs.get('port', 5432),
                    dbname=self._kwargs.get('dbname', 'omega'),
                    user=self._kwargs.get('user', 'postgres'),
                    password=self._kwargs.get('password', ''),
                )
            except ImportError:
                raise ImportError("psycopg2 is required for PostgreSQL support")
        elif self._db_type == 'mysql':
            try:
                import mysql.connector
                return mysql.connector.connect(
                    host=self._kwargs.get('host', 'localhost'),
                    port=self._kwargs.get('port', 3306),
                    database=self._kwargs.get('dbname', 'omega'),
                    user=self._kwargs.get('user', 'root'),
                    password=self._kwargs.get('password', ''),
                )
            except ImportError:
                raise ImportError("mysql-connector-python is required for MySQL support")
        else:
            raise ValueError(f"Unsupported database type: {self._db_type}")

    @property
    def stats(self) -> Dict[str, int]:
        with self._lock:
            return {
                'pool_size': len(self._pool),
                'in_use': len(self._in_use),
                'total_created': self._created,
                'max_connections': self._max_connections,
            }


# ─── Database ─────────────────────────────────────────────────────────────────


class Database:
    """
    Unified database interface supporting SQLite, PostgreSQL, and MySQL.

    Features:
    - Connection pooling
    - Query builder
    - Transaction support
    - Migration integration
    - Automatic retry on transient errors
    """

    def __init__(
        self,
        db_type: str = 'sqlite',
        max_connections: int = 10,
        retry_attempts: int = 3,
        retry_delay: float = 0.5,
        **kwargs
    ):
        self._db_type = db_type
        self._retry_attempts = retry_attempts
        self._retry_delay = retry_delay
        self._pool = ConnectionPool(db_type=db_type, max_connections=max_connections, **kwargs)
        self._local = threading.local()
        self._migrations_applied: List[str] = []

        # Placeholder style per dialect
        self._placeholder = '%s' if db_type in ('postgresql', 'mysql') else '?'

        logger.info(f"Database initialized: type={db_type}, pool_size={max_connections}")

    @contextmanager
    def connection(self):
        """Context manager that yields a pooled connection."""
        conn = self._pool.get_connection()
        try:
            yield conn
        finally:
            self._pool.release_connection(conn)

    @contextmanager
    def transaction(self):
        """Context manager for database transactions with auto-commit/rollback."""
        conn = self._pool.get_connection()
        try:
            conn.execute("BEGIN" if self._db_type == 'sqlite' else "BEGIN")
            self._local.conn = conn
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            if hasattr(self._local, 'conn'):
                del self._local.conn
            self._pool.release_connection(conn)

    def execute(self, sql: str, params: Optional[List[Any]] = None, fetch: bool = False) -> Optional[List[Dict[str, Any]]]:
        """Execute a SQL statement with optional retry logic."""
        adapted_sql = self._adapt_sql(sql)
        adapted_params = self._adapt_params(params or [])

        for attempt in range(self._retry_attempts):
            try:
                with self.connection() as conn:
                    cursor = conn.cursor()
                    cursor.execute(adapted_sql, adapted_params)

                    if fetch:
                        rows = cursor.fetchall()
                        if self._db_type == 'sqlite':
                            return [dict(row) for row in rows]
                        else:
                            columns = [desc[0] for desc in cursor.description] if cursor.description else []
                            return [dict(zip(columns, row)) for row in rows]
                    else:
                        conn.commit()
                        return None
            except Exception as e:
                if attempt < self._retry_attempts - 1 and self._is_transient_error(e):
                    logger.warning(f"Transient error (attempt {attempt + 1}): {e}")
                    time.sleep(self._retry_delay * (attempt + 1))
                else:
                    raise

    def executemany(self, sql: str, params_list: List[List[Any]]) -> None:
        """Execute a SQL statement with multiple parameter sets."""
        adapted_sql = self._adapt_sql(sql)
        with self.connection() as conn:
            cursor = conn.cursor()
            adapted_params = [self._adapt_params(p) for p in params_list]
            cursor.executemany(adapted_sql, adapted_params)
            conn.commit()

    def fetch_one(self, sql: str, params: Optional[List[Any]] = None) -> Optional[Dict[str, Any]]:
        """Fetch a single row."""
        adapted_sql = self._adapt_sql(sql)
        adapted_params = self._adapt_params(params or [])

        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(adapted_sql, adapted_params)
            row = cursor.fetchone()
            if row is None:
                return None
            if self._db_type == 'sqlite':
                return dict(row)
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
            return dict(zip(columns, row))

    def fetch_all(self, sql: str, params: Optional[List[Any]] = None) -> List[Dict[str, Any]]:
        """Fetch all rows."""
        result = self.execute(sql, params, fetch=True)
        return result or []

    def table(self, name: str) -> QueryBuilder:
        """Start building a query for a table."""
        return QueryBuilder(name, dialect=self._db_type)

    def create_table(self, table_name: str, columns: Dict[str, str], if_not_exists: bool = True) -> None:
        """Create a table from column definitions."""
        exists_clause = "IF NOT EXISTS " if if_not_exists else ""
        col_defs = ', '.join([f"{name} {dtype}" for name, dtype in columns.items()])
        sql = f"CREATE TABLE {exists_clause}{table_name} ({col_defs})"
        self.execute(sql)

    def drop_table(self, table_name: str, if_exists: bool = True) -> None:
        """Drop a table."""
        exists_clause = "IF EXISTS " if if_exists else ""
        self.execute(f"DROP TABLE {exists_clause}{table_name}")

    def table_exists(self, table_name: str) -> bool:
        """Check if a table exists."""
        if self._db_type == 'sqlite':
            result = self.fetch_one(
                "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                [table_name]
            )
            return result is not None
        elif self._db_type == 'postgresql':
            result = self.fetch_one(
                "SELECT EXISTS(SELECT 1 FROM information_schema.tables WHERE table_name=%s)",
                [table_name]
            )
            return result and list(result.values())[0]
        elif self._db_type == 'mysql':
            result = self.fetch_one(
                "SELECT COUNT(*) as cnt FROM information_schema.tables WHERE table_name=%s",
                [table_name]
            )
            return result and result.get('cnt', 0) > 0
        return False

    def get_columns(self, table_name: str) -> List[Dict[str, Any]]:
        """Get column information for a table."""
        if self._db_type == 'sqlite':
            return self.fetch_all(f"PRAGMA table_info({table_name})")
        elif self._db_type == 'postgresql':
            return self.fetch_all(
                "SELECT column_name, data_type, is_nullable FROM information_schema.columns WHERE table_name=%s",
                [table_name]
            )
        elif self._db_type == 'mysql':
            return self.fetch_all(
                "SELECT COLUMN_NAME as column_name, DATA_TYPE as data_type, IS_NULLABLE as is_nullable "
                "FROM information_schema.columns WHERE table_name=%s",
                [table_name]
            )
        return []

    def last_insert_id(self) -> Optional[int]:
        """Get the last inserted row ID."""
        if self._db_type == 'sqlite':
            result = self.fetch_one("SELECT last_insert_rowid() as id")
            return result['id'] if result else None
        elif self._db_type == 'mysql':
            result = self.fetch_one("SELECT LAST_INSERT_ID() as id")
            return result['id'] if result else None
        return None

    def close(self) -> None:
        """Close all connections in the pool."""
        self._pool.close_all()

    def _adapt_sql(self, sql: str) -> str:
        if self._db_type in ('postgresql', 'mysql'):
            return sql.replace('?', '%s')
        return sql

    def _adapt_params(self, params: List[Any]) -> List[Any]:
        adapted = []
        for p in params:
            if isinstance(p, bool):
                adapted.append(int(p) if self._db_type == 'sqlite' else p)
            elif isinstance(p, datetime):
                adapted.append(p.isoformat())
            else:
                adapted.append(p)
        return adapted

    def _is_transient_error(self, error: Exception) -> bool:
        msg = str(error).lower()
        transient_keywords = ['lock', 'timeout', 'busy', 'deadlock', 'connection reset']
        return any(kw in msg for kw in transient_keywords)

    @property
    def pool_stats(self) -> Dict[str, int]:
        return self._pool.stats
