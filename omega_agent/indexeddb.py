"""
IndexedDB - Database creation/upgrades, object store CRUD, index queries,
transaction management, cursor iteration, and data export/import for the
Omega Browser Agent.
"""

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from playwright.async_api import Page

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Types / enums
# ---------------------------------------------------------------------------

class TransactionMode(Enum):
    READONLY = "readonly"
    READWRITE = "readwrite"
    VERSIONCHANGE = "versionchange"


class KeyPathType(Enum):
    STRING = "string"
    ARRAY = "array"
    NONE = "none"


class CursorDirection(Enum):
    NEXT = "next"
    NEXTUNIQUE = "nextunique"
    PREV = "prev"
    PREVUNIQUE = "prevunique"


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class ObjectStoreConfig:
    """Configuration for creating an object store."""
    name: str
    key_path: Optional[Union[str, List[str]]] = None
    auto_increment: bool = True
    indexes: List[Dict[str, Any]] = field(default_factory=list)
    """
    Each index dict: { "name": str, "keyPath": str|list, "unique": bool, "multiEntry": bool }
    """

    def to_create_options(self) -> Dict[str, Any]:
        opts: Dict[str, Any] = {"autoIncrement": self.auto_increment}
        if self.key_path is not None:
            opts["keyPath"] = self.key_path
        return opts


@dataclass
class IndexConfig:
    """Configuration for creating an index on an object store."""
    name: str
    key_path: Union[str, List[str]]
    unique: bool = False
    multi_entry: bool = False

    def to_options(self) -> Dict[str, Any]:
        return {
            "unique": self.unique,
            "multiEntry": self.multi_entry,
        }


@dataclass
class QueryResult:
    """Result of an IndexedDB query."""
    success: bool
    data: Any = None
    count: int = 0
    error: Optional[str] = None
    elapsed_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "count": self.count,
            "error": self.error,
            "elapsed_ms": self.elapsed_ms,
        }


@dataclass
class DatabaseInfo:
    """Metadata about an IndexedDB database."""
    name: str
    version: int
    object_stores: List[str] = field(default_factory=list)


@dataclass
class StoreInfo:
    """Metadata about an object store."""
    name: str
    key_path: Optional[Any] = None
    auto_increment: bool = False
    indexes: List[str] = field(default_factory=list)
    count: int = 0


@dataclass
class ExportData:
    """Exported database snapshot."""
    database_name: str
    version: int
    exported_at: float = field(default_factory=time.time)
    stores: Dict[str, List[Any]] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(
            {
                "database_name": self.database_name,
                "version": self.version,
                "exported_at": self.exported_at,
                "stores": self.stores,
            },
            default=str,
            indent=2,
        )


# ---------------------------------------------------------------------------
# IndexedDB Manager
# ---------------------------------------------------------------------------

class IndexedDBManager:
    """
    Manages IndexedDB databases from a Playwright page: create/upgrade databases,
    CRUD on object stores, index queries, transactions, cursor iteration, and
    data export/import.
    """

    def __init__(self, page: Page):
        self._page = page
        self._databases: Dict[str, DatabaseInfo] = {}

    # -- Database creation / upgrade ----------------------------------------

    async def open_database(
        self,
        name: str,
        version: Optional[int] = None,
        stores: Optional[List[ObjectStoreConfig]] = None,
        upgrade_handler: Optional[str] = None,
    ) -> DatabaseInfo:
        """
        Open (or create) an IndexedDB database.  If *stores* is provided they
        will be created during the onupgradeneeded event.
        """
        store_configs = stores or []
        store_json = json.dumps(
            [
                {
                    "name": s.name,
                    "keyPath": s.key_path,
                    "autoIncrement": s.auto_increment,
                    "indexes": s.indexes,
                }
                for s in store_configs
            ]
        )

        version_arg = version if version else "undefined"

        result = await self._page.evaluate(
            f"""([dbName, dbVersion, storeConfigs]) => {{
                return new Promise((resolve, reject) => {{
                    const req = indexedDB.open(dbName, dbVersion || undefined);
                    req.onerror = () => reject(new Error(req.error?.message || 'open failed'));
                    req.onupgradeneeded = (event) => {{
                        const db = event.target.result;
                        for (const cfg of storeConfigs) {{
                            if (!db.objectStoreNames.contains(cfg.name)) {{
                                const store = db.createObjectStore(cfg.name, {{
                                    keyPath: cfg.keyPath !== null ? cfg.keyPath : undefined,
                                    autoIncrement: cfg.autoIncrement,
                                }});
                                if (cfg.indexes) {{
                                    for (const idx of cfg.indexes) {{
                                        store.createIndex(idx.name, idx.keyPath, {{
                                            unique: idx.unique || false,
                                            multiEntry: idx.multiEntry || false,
                                        }});
                                    }}
                                }}
                            }}
                        }}
                    }};
                    req.onsuccess = () => {{
                        const db = req.result;
                        const storeNames = Array.from(db.objectStoreNames);
                        db.close();
                        resolve({{ name: dbName, version: db.version, objectStores: storeNames }});
                    }};
                }});
            }}""",
            [name, version_arg, json.loads(store_json)],
        )

        info = DatabaseInfo(
            name=result["name"],
            version=result["version"],
            object_stores=result.get("objectStores", []),
        )
        self._databases[name] = info
        logger.info(
            "Opened IndexedDB '%s' v%d with stores: %s",
            name, info.version, info.object_stores,
        )
        return info

    async def delete_database(self, name: str) -> bool:
        """Delete an entire IndexedDB database."""
        result = await self._page.evaluate(
            """(dbName) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.deleteDatabase(dbName);
                    req.onerror = () => reject(new Error(req.error?.message || 'delete failed'));
                    req.onsuccess = () => resolve(true);
                    req.onblocked = () => resolve({ blocked: true });
                });
            }""",
            [name],
        )
        if isinstance(result, dict) and result.get("blocked"):
            logger.warning("delete_database blocked for '%s'", name)
            return False
        self._databases.pop(name, None)
        logger.info("Deleted IndexedDB '%s'", name)
        return result is True

    async def get_database_info(self, name: str) -> Optional[DatabaseInfo]:
        """Get metadata about an IndexedDB database."""
        result = await self._page.evaluate(
            """(dbName) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message || 'open failed'));
                    req.onsuccess = () => {
                        const db = req.result;
                        const info = {
                            name: db.name,
                            version: db.version,
                            objectStores: Array.from(db.objectStoreNames),
                        };
                        db.close();
                        resolve(info);
                    };
                });
            }""",
            [name],
        )
        return DatabaseInfo(
            name=result["name"],
            version=result["version"],
            object_stores=result.get("objectStores", []),
        )

    async def list_databases(self) -> List[DatabaseInfo]:
        """List all IndexedDB databases (requires browser support)."""
        result = await self._page.evaluate(
            """() => {
                if (!indexedDB.databases) return [];
                return indexedDB.databases().then(dbs => dbs.map(d => ({
                    name: d.name,
                    version: d.version,
                    objectStores: [],
                })));
            }"""
        )
        if not isinstance(result, list):
            return []
        return [
            DatabaseInfo(name=d["name"], version=d["version"]) for d in result
        ]

    # -- Object store CRUD --------------------------------------------------

    async def add(
        self,
        db_name: str,
        store_name: str,
        data: Any,
        key: Optional[Any] = None,
    ) -> Any:
        """Add a record to an object store. Returns the generated/auto key."""
        result = await self._page.evaluate(
            """([dbName, storeName, data, key]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readwrite');
                        const store = tx.objectStore(storeName);
                        const addReq = key !== undefined && key !== null
                            ? store.add(data, key)
                            : store.add(data);
                        addReq.onsuccess = () => resolve(addReq.result);
                        addReq.onerror = () => reject(new Error(addReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name, data, key],
        )
        return result

    async def put(
        self,
        db_name: str,
        store_name: str,
        data: Any,
        key: Optional[Any] = None,
    ) -> Any:
        """Put (insert or update) a record."""
        result = await self._page.evaluate(
            """([dbName, storeName, data, key]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readwrite');
                        const store = tx.objectStore(storeName);
                        const putReq = key !== undefined && key !== null
                            ? store.put(data, key)
                            : store.put(data);
                        putReq.onsuccess = () => resolve(putReq.result);
                        putReq.onerror = () => reject(new Error(putReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name, data, key],
        )
        return result

    async def get(
        self, db_name: str, store_name: str, key: Any
    ) -> Optional[Any]:
        """Retrieve a single record by primary key."""
        result = await self._page.evaluate(
            """([dbName, storeName, key]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readonly');
                        const store = tx.objectStore(storeName);
                        const getReq = store.get(key);
                        getReq.onsuccess = () => resolve(getReq.result ?? null);
                        getReq.onerror = () => reject(new Error(getReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name, key],
        )
        return result

    async def delete(
        self, db_name: str, store_name: str, key: Any
    ) -> bool:
        """Delete a record by primary key."""
        result = await self._page.evaluate(
            """([dbName, storeName, key]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readwrite');
                        const store = tx.objectStore(storeName);
                        const delReq = store.delete(key);
                        delReq.onsuccess = () => resolve(true);
                        delReq.onerror = () => reject(new Error(delReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name, key],
        )
        return result is True

    async def clear(self, db_name: str, store_name: str) -> bool:
        """Remove all records from an object store."""
        result = await self._page.evaluate(
            """([dbName, storeName]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readwrite');
                        const store = tx.objectStore(storeName);
                        const clearReq = store.clear();
                        clearReq.onsuccess = () => resolve(true);
                        clearReq.onerror = () => reject(new Error(clearReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name],
        )
        return result is True

    async def count(self, db_name: str, store_name: str) -> int:
        """Count records in an object store."""
        result = await self._page.evaluate(
            """([dbName, storeName]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readonly');
                        const store = tx.objectStore(storeName);
                        const cntReq = store.count();
                        cntReq.onsuccess = () => resolve(cntReq.result);
                        cntReq.onerror = () => reject(new Error(cntReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name],
        )
        return result

    async def get_all(
        self,
        db_name: str,
        store_name: str,
        limit: Optional[int] = None,
    ) -> List[Any]:
        """Retrieve all records from a store, optionally limited."""
        result = await self._page.evaluate(
            """([dbName, storeName, limit]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readonly');
                        const store = tx.objectStore(storeName);
                        const getAllReq = limit ? store.getAll(null, limit) : store.getAll();
                        getAllReq.onsuccess = () => resolve(getAllReq.result);
                        getAllReq.onerror = () => reject(new Error(getAllReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name, limit],
        )
        return result if isinstance(result, list) else []

    async def get_all_keys(
        self,
        db_name: str,
        store_name: str,
        limit: Optional[int] = None,
    ) -> List[Any]:
        """Retrieve all primary keys from a store."""
        result = await self._page.evaluate(
            """([dbName, storeName, limit]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readonly');
                        const store = tx.objectStore(storeName);
                        const getAllKeysReq = limit
                            ? store.getAllKeys(null, limit)
                            : store.getAllKeys();
                        getAllKeysReq.onsuccess = () => resolve(getAllKeysReq.result);
                        getAllKeysReq.onerror = () => reject(new Error(getAllKeysReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name, limit],
        )
        return result if isinstance(result, list) else []

    # -- Bulk operations ----------------------------------------------------

    async def bulk_add(
        self, db_name: str, store_name: str, records: List[Any]
    ) -> List[Any]:
        """Add multiple records in a single transaction."""
        result = await self._page.evaluate(
            """([dbName, storeName, records]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readwrite');
                        const store = tx.objectStore(storeName);
                        const keys = [];
                        let idx = 0;
                        function next() {
                            if (idx >= records.length) {
                                tx.oncomplete = () => { db.close(); resolve(keys); };
                                return;
                            }
                            const r = store.add(records[idx]);
                            r.onsuccess = () => { keys.push(r.result); idx++; next(); };
                            r.onerror = () => reject(new Error(r.error?.message));
                        }
                        next();
                    };
                });
            }""",
            [db_name, store_name, records],
        )
        return result if isinstance(result, list) else []

    async def bulk_put(
        self, db_name: str, store_name: str, records: List[Any]
    ) -> List[Any]:
        """Put (insert/update) multiple records in a single transaction."""
        result = await self._page.evaluate(
            """([dbName, storeName, records]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readwrite');
                        const store = tx.objectStore(storeName);
                        const keys = [];
                        let idx = 0;
                        function next() {
                            if (idx >= records.length) {
                                tx.oncomplete = () => { db.close(); resolve(keys); };
                                return;
                            }
                            const r = store.put(records[idx]);
                            r.onsuccess = () => { keys.push(r.result); idx++; next(); };
                            r.onerror = () => reject(new Error(r.error?.message));
                        }
                        next();
                    };
                });
            }""",
            [db_name, store_name, records],
        )
        return result if isinstance(result, list) else []

    async def bulk_delete(
        self, db_name: str, store_name: str, keys: List[Any]
    ) -> bool:
        """Delete multiple records by key in a single transaction."""
        result = await self._page.evaluate(
            """([dbName, storeName, keys]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readwrite');
                        const store = tx.objectStore(storeName);
                        let idx = 0;
                        function next() {
                            if (idx >= keys.length) {
                                tx.oncomplete = () => { db.close(); resolve(true); };
                                return;
                            }
                            const r = store.delete(keys[idx]);
                            r.onsuccess = () => { idx++; next(); };
                            r.onerror = () => reject(new Error(r.error?.message));
                        }
                        next();
                    };
                });
            }""",
            [db_name, store_name, keys],
        )
        return result is True

    # -- Index queries ------------------------------------------------------

    async def get_from_index(
        self,
        db_name: str,
        store_name: str,
        index_name: str,
        key: Any,
    ) -> Optional[Any]:
        """Query an index for a single record matching *key*."""
        result = await self._page.evaluate(
            """([dbName, storeName, indexName, key]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readonly');
                        const store = tx.objectStore(storeName);
                        const index = store.index(indexName);
                        const getReq = index.get(key);
                        getReq.onsuccess = () => resolve(getReq.result ?? null);
                        getReq.onerror = () => reject(new Error(getReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name, index_name, key],
        )
        return result

    async def get_all_from_index(
        self,
        db_name: str,
        store_name: str,
        index_name: str,
        key: Optional[Any] = None,
        limit: Optional[int] = None,
    ) -> List[Any]:
        """Query an index for all records, optionally filtered by key."""
        result = await self._page.evaluate(
            """([dbName, storeName, indexName, key, limit]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readonly');
                        const store = tx.objectStore(storeName);
                        const index = store.index(indexName);
                        const query = key !== undefined && key !== null ? key : null;
                        const getAllReq = limit
                            ? index.getAll(query, limit)
                            : index.getAll(query);
                        getAllReq.onsuccess = () => resolve(getAllReq.result);
                        getAllReq.onerror = () => reject(new Error(getAllReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name, index_name, key, limit],
        )
        return result if isinstance(result, list) else []

    async def get_all_keys_from_index(
        self,
        db_name: str,
        store_name: str,
        index_name: str,
        key: Optional[Any] = None,
        limit: Optional[int] = None,
    ) -> List[Any]:
        """Query an index for all keys matching *key*."""
        result = await self._page.evaluate(
            """([dbName, storeName, indexName, key, limit]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readonly');
                        const store = tx.objectStore(storeName);
                        const index = store.index(indexName);
                        const query = key !== undefined && key !== null ? key : null;
                        const getAllKeysReq = limit
                            ? index.getAllKeys(query, limit)
                            : index.getAllKeys(query);
                        getAllKeysReq.onsuccess = () => resolve(getAllKeysReq.result);
                        getAllKeysReq.onerror = () => reject(new Error(getAllKeysReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name, index_name, key, limit],
        )
        return result if isinstance(result, list) else []

    async def count_from_index(
        self,
        db_name: str,
        store_name: str,
        index_name: str,
        key: Optional[Any] = None,
    ) -> int:
        """Count records in an index, optionally filtered by key."""
        result = await self._page.evaluate(
            """([dbName, storeName, indexName, key]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readonly');
                        const store = tx.objectStore(storeName);
                        const index = store.index(indexName);
                        const query = key !== undefined && key !== null
                            ? IDBKeyRange.only(key)
                            : undefined;
                        const cntReq = index.count(query);
                        cntReq.onsuccess = () => resolve(cntReq.result);
                        cntReq.onerror = () => reject(new Error(cntReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name, index_name, key],
        )
        return result

    # -- Key range queries --------------------------------------------------

    async def get_by_range(
        self,
        db_name: str,
        store_name: str,
        lower: Optional[Any] = None,
        upper: Optional[Any] = None,
        lower_open: bool = False,
        upper_open: bool = False,
        limit: Optional[int] = None,
        direction: CursorDirection = CursorDirection.NEXT,
    ) -> List[Any]:
        """Get records within a key range."""
        result = await self._page.evaluate(
            """([dbName, storeName, lower, upper, lowerOpen, upperOpen, limit, direction]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readonly');
                        const store = tx.objectStore(storeName);
                        let range = null;
                        if (lower !== null && upper !== null) {
                            range = IDBKeyRange.bound(lower, upper, lowerOpen, upperOpen);
                        } else if (lower !== null) {
                            range = lowerOpen ? IDBKeyRange.lowerBound(lower, true) : IDBKeyRange.lowerBound(lower);
                        } else if (upper !== null) {
                            range = upperOpen ? IDBKeyRange.upperBound(upper, true) : IDBKeyRange.upperBound(upper);
                        }
                        const results = [];
                        const cursorReq = store.openCursor(range, direction);
                        cursorReq.onsuccess = (event) => {
                            const cursor = event.target.result;
                            if (!cursor || (limit && results.length >= limit)) {
                                resolve(results);
                                return;
                            }
                            results.push(cursor.value);
                            cursor.continue();
                        };
                        cursorReq.onerror = () => reject(new Error(cursorReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name, lower, upper, lower_open, upper_open, limit, direction.value],
        )
        return result if isinstance(result, list) else []

    # -- Cursor iteration ---------------------------------------------------

    async def iterate_with_cursor(
        self,
        db_name: str,
        store_name: str,
        callback_js: Optional[str] = None,
        direction: CursorDirection = CursorDirection.NEXT,
        limit: Optional[int] = None,
    ) -> List[Any]:
        """
        Iterate over all records using a cursor.  Optionally supply
        *callback_js* -- JavaScript that receives ``(cursor, results)``
        and should push to *results* and call ``cursor.continue()``.
        """
        default_callback = """(cursor, results) => {
            results.push(cursor.value);
            cursor.continue();
        }"""
        cb = callback_js or default_callback

        result = await self._page.evaluate(
            f"""([dbName, storeName, direction, limit]) => {{
                return new Promise((resolve, reject) => {{
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {{
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readonly');
                        const store = tx.objectStore(storeName);
                        const results = [];
                        const cursorReq = store.openCursor(null, direction);
                        cursorReq.onsuccess = (event) => {{
                            const cursor = event.target.result;
                            if (!cursor || (limit && results.length >= limit)) {{
                                resolve(results);
                                return;
                            }}
                            const callback = {cb};
                            callback(cursor, results);
                        }};
                        cursorReq.onerror = () => reject(new Error(cursorReq.error?.message));
                        tx.oncomplete = () => db.close();
                    }};
                }});
            }}""",
            [db_name, store_name, direction.value, limit],
        )
        return result if isinstance(result, list) else []

    async def iterate_index_with_cursor(
        self,
        db_name: str,
        store_name: str,
        index_name: str,
        key_range: Optional[Dict[str, Any]] = None,
        direction: CursorDirection = CursorDirection.NEXT,
        limit: Optional[int] = None,
    ) -> List[Any]:
        """Iterate over an index using a cursor."""
        result = await self._page.evaluate(
            """([dbName, storeName, indexName, keyRange, direction, limit]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readonly');
                        const store = tx.objectStore(storeName);
                        const index = store.index(indexName);
                        let range = null;
                        if (keyRange) {
                            if (keyRange.only !== undefined) {
                                range = IDBKeyRange.only(keyRange.only);
                            } else if (keyRange.lower !== undefined && keyRange.upper !== undefined) {
                                range = IDBKeyRange.bound(
                                    keyRange.lower, keyRange.upper,
                                    keyRange.lowerOpen || false, keyRange.upperOpen || false
                                );
                            } else if (keyRange.lower !== undefined) {
                                range = IDBKeyRange.lowerBound(keyRange.lower, keyRange.lowerOpen || false);
                            } else if (keyRange.upper !== undefined) {
                                range = IDBKeyRange.upperBound(keyRange.upper, keyRange.upperOpen || false);
                            }
                        }
                        const results = [];
                        const cursorReq = index.openCursor(range, direction);
                        cursorReq.onsuccess = (event) => {
                            const cursor = event.target.result;
                            if (!cursor || (limit && results.length >= limit)) {
                                resolve(results);
                                return;
                            }
                            results.push({ key: cursor.key, value: cursor.value, primaryKey: cursor.primaryKey });
                            cursor.continue();
                        };
                        cursorReq.onerror = () => reject(new Error(cursorReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name, index_name, key_range, direction.value, limit],
        )
        return result if isinstance(result, list) else []

    # -- Store info ---------------------------------------------------------

    async def get_store_info(
        self, db_name: str, store_name: str
    ) -> StoreInfo:
        """Get metadata and record count for an object store."""
        result = await self._page.evaluate(
            """([dbName, storeName]) => {
                return new Promise((resolve, reject) => {
                    const req = indexedDB.open(dbName);
                    req.onerror = () => reject(new Error(req.error?.message));
                    req.onsuccess = () => {
                        const db = req.result;
                        const tx = db.transaction(storeName, 'readonly');
                        const store = tx.objectStore(storeName);
                        const indexes = Array.from(store.indexNames);
                        const cntReq = store.count();
                        cntReq.onsuccess = () => {
                            resolve({
                                name: storeName,
                                keyPath: store.keyPath,
                                autoIncrement: store.autoIncrement,
                                indexes,
                                count: cntReq.result,
                            });
                        };
                        cntReq.onerror = () => reject(new Error(cntReq.error?.message));
                        tx.oncomplete = () => db.close();
                    };
                });
            }""",
            [db_name, store_name],
        )
        return StoreInfo(
            name=result["name"],
            key_path=result.get("keyPath"),
            auto_increment=result.get("autoIncrement", False),
            indexes=result.get("indexes", []),
            count=result.get("count", 0),
        )

    # -- Data export / import -----------------------------------------------

    async def export_database(self, db_name: str) -> ExportData:
        """Export all object stores and their records as JSON-serialisable data."""
        db_info = await self.get_database_info(db_name)
        if db_info is None:
            raise ValueError(f"Database '{db_name}' not found")

        stores_data: Dict[str, List[Any]] = {}
        for store_name in db_info.object_stores:
            records = await self.get_all(db_name, store_name)
            stores_data[store_name] = records

        export = ExportData(
            database_name=db_name,
            version=db_info.version,
            stores=stores_data,
        )
        logger.info(
            "Exported '%s': %d stores, %d total records",
            db_name,
            len(stores_data),
            sum(len(v) for v in stores_data.values()),
        )
        return export

    async def export_database_json(self, db_name: str) -> str:
        """Export a database as a JSON string."""
        export = await self.export_database(db_name)
        return export.to_json()

    async def import_database(
        self,
        data: Union[ExportData, Dict[str, Any], str],
        overwrite: bool = False,
    ) -> DatabaseInfo:
        """Import a previously exported database snapshot."""
        if isinstance(data, str):
            data = json.loads(data)
        if isinstance(data, ExportData):
            payload = data
        else:
            payload = ExportData(
                database_name=data["database_name"],
                version=data.get("version", 1),
                stores=data.get("stores", {}),
            )

        if overwrite:
            await self.delete_database(payload.database_name)

        # Create the database with all stores
        stores = [
            ObjectStoreConfig(name=store_name, key_path=None, auto_increment=True)
            for store_name in payload.stores
        ]
        db_info = await self.open_database(
            payload.database_name, version=payload.version, stores=stores
        )

        # Import records
        for store_name, records in payload.stores.items():
            if records:
                await self.bulk_add(payload.database_name, store_name, records)

        logger.info(
            "Imported '%s': %d stores, %d records",
            payload.database_name,
            len(payload.stores),
            sum(len(v) for v in payload.stores.values()),
        )
        return db_info

    async def import_from_json(self, json_str: str, overwrite: bool = False) -> DatabaseInfo:
        """Convenience wrapper to import from a JSON string."""
        return await self.import_database(json_str, overwrite=overwrite)

    # -- Utilities ----------------------------------------------------------

    async def copy_store(
        self,
        db_name: str,
        source_store: str,
        target_store: str,
    ) -> int:
        """Copy all records from one object store to another."""
        records = await self.get_all(db_name, source_store)
        if records:
            await self.bulk_add(db_name, target_store, records)
        return len(records)

    def get_known_databases(self) -> List[DatabaseInfo]:
        """Return databases opened/known during this session."""
        return list(self._databases.values())
