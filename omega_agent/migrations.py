"""
Database Migration System for Omega Browser Agent

Provides schema versioning, migration creation/execution/rollback,
data migrations, and full migration history tracking.
"""

import hashlib
import importlib.util
import logging
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .database import Database

logger = logging.getLogger(__name__)


# ─── Migration Schema ─────────────────────────────────────────────────────────


MIGRATIONS_TABLE = '_migrations'

MIGRATIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS _migrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    checksum TEXT NOT NULL,
    applied_at TEXT NOT NULL,
    execution_time_ms INTEGER,
    status TEXT NOT NULL DEFAULT 'applied'
)
"""

SCHEMA_VERSION_SQL = """
CREATE TABLE IF NOT EXISTS _schema_version (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    version TEXT NOT NULL,
    updated_at TEXT NOT NULL
)
"""


# ─── Migration Classes ────────────────────────────────────────────────────────


class MigrationStep:
    """A single migration step with up and down operations."""

    def __init__(
        self,
        version: str,
        name: str,
        description: str = '',
        up_sql: Optional[str] = None,
        down_sql: Optional[str] = None,
        up_fn: Optional[Callable[['Database'], None]] = None,
        down_fn: Optional[Callable[['Database'], None]] = None,
    ):
        self.version = version
        self.name = name
        self.description = description
        self.up_sql = up_sql
        self.down_sql = down_sql
        self.up_fn = up_fn
        self.down_fn = down_fn
        self.checksum = self._compute_checksum()

    def _compute_checksum(self) -> str:
        content = f"{self.version}:{self.name}:{self.up_sql or ''}:{self.down_sql or ''}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]

    def to_dict(self) -> Dict[str, Any]:
        return {
            'version': self.version,
            'name': self.name,
            'description': self.description,
            'checksum': self.checksum,
            'has_sql': bool(self.up_sql or self.down_sql),
            'has_function': bool(self.up_fn or self.down_fn),
        }


class MigrationFile:
    """Represents a migration loaded from a Python file."""

    def __init__(self, filepath: Path):
        self.filepath = filepath
        self.name = filepath.stem
        self.version = self._extract_version()
        self._module = None

    def _extract_version(self) -> str:
        parts = self.name.split('_', 1)
        return parts[0] if parts else self.name

    def load(self) -> Any:
        if self._module is None:
            spec = importlib.util.spec_from_file_location(self.name, self.filepath)
            self._module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self._module)
        return self._module

    def get_steps(self) -> List[MigrationStep]:
        mod = self.load()
        steps = []
        if hasattr(mod, 'migrate'):
            steps.append(MigrationStep(
                version=self.version,
                name=self.name,
                description=getattr(mod, 'description', ''),
                up_fn=getattr(mod, 'migrate', None),
                down_fn=getattr(mod, 'rollback', None),
            ))
        if hasattr(mod, 'steps'):
            for step in mod.steps:
                if isinstance(step, MigrationStep):
                    steps.append(step)
        return steps


# ─── Migration Manager ────────────────────────────────────────────────────────


class MigrationManager:
    """
    Full-featured migration manager with:
    - Schema and data migrations
    - Forward and backward execution
    - Version tracking and history
    - Checksum validation
    - Dry-run support
    - Migration file discovery
    """

    def __init__(self, db: Database, migrations_dir: Optional[str] = None):
        self._db = db
        self._migrations_dir = Path(migrations_dir) if migrations_dir else None
        self._registered_steps: List[MigrationStep] = []
        self._initialized = False

    def _ensure_initialized(self) -> None:
        if not self._initialized:
            self._init_tracking_tables()
            self._initialized = True

    def _init_tracking_tables(self) -> None:
        self._db.execute(MIGRATIONS_TABLE_SQL)
        self._db.execute(SCHEMA_VERSION_SQL)

        # Initialize schema version if empty
        existing = self._db.fetch_one("SELECT id FROM _schema_version WHERE id = 1")
        if not existing:
            self._db.execute(
                "INSERT INTO _schema_version (id, version, updated_at) VALUES (1, '0', ?)",
                [datetime.utcnow().isoformat()]
            )

    # ── Registration ──

    def register(self, step: MigrationStep) -> None:
        """Register a migration step programmatically."""
        self._registered_steps.append(step)

    def register_many(self, steps: List[MigrationStep]) -> None:
        """Register multiple migration steps."""
        self._registered_steps.extend(steps)

    def _discover_file_migrations(self) -> List[MigrationStep]:
        """Discover migration files from the migrations directory."""
        if not self._migrations_dir or not self._migrations_dir.exists():
            return []

        steps = []
        for filepath in sorted(self._migrations_dir.glob('*.py')):
            if filepath.name.startswith('__'):
                continue
            try:
                mf = MigrationFile(filepath)
                steps.extend(mf.get_steps())
            except Exception as e:
                logger.error(f"Failed to load migration file {filepath}: {e}")
        return steps

    def _get_all_steps(self) -> List[MigrationStep]:
        """Get all migration steps (registered + file-based), sorted by version."""
        all_steps = list(self._registered_steps)
        all_steps.extend(self._discover_file_migrations())

        # Deduplicate by version
        seen = set()
        unique = []
        for step in all_steps:
            if step.version not in seen:
                seen.add(step.version)
                unique.append(step)

        unique.sort(key=lambda s: s.version)
        return unique

    # ── Applied Migrations ──

    def _get_applied(self) -> List[Dict[str, Any]]:
        """Get list of applied migrations from tracking table."""
        self._ensure_initialized()
        return self._db.fetch_all(
            "SELECT * FROM _migrations WHERE status = 'applied' ORDER BY version"
        )

    def _get_applied_versions(self) -> set:
        """Get set of applied migration versions."""
        return {row['version'] for row in self._get_applied()}

    def _is_applied(self, version: str) -> bool:
        applied = self._get_applied_versions()
        return version in applied

    # ── Execution ──

    def migrate(self, target_version: Optional[str] = None, dry_run: bool = False) -> List[Dict[str, Any]]:
        """
        Apply pending migrations up to target version.

        Args:
            target_version: Stop after reaching this version. None means apply all.
            dry_run: If True, only show what would be executed.

        Returns:
            List of migration results.
        """
        self._ensure_initialized()
        all_steps = self._get_all_steps()
        applied_versions = self._get_applied_versions()
        results = []

        for step in all_steps:
            if step.version in applied_versions:
                continue

            if target_version and step.version > target_version:
                break

            result = self._apply_step(step, dry_run=dry_run)
            results.append(result)

            if not result['success']:
                logger.error(f"Migration {step.version} failed: {result.get('error')}")
                break

        return results

    def _apply_step(self, step: MigrationStep, dry_run: bool = False) -> Dict[str, Any]:
        """Apply a single migration step."""
        result = {
            'version': step.version,
            'name': step.name,
            'description': step.description,
            'checksum': step.checksum,
            'success': False,
            'dry_run': dry_run,
            'execution_time_ms': 0,
            'error': None,
        }

        if dry_run:
            result['success'] = True
            result['dry_run'] = True
            logger.info(f"[DRY RUN] Would apply: {step.version} - {step.name}")
            return result

        start_time = time.time()
        try:
            # Execute the migration
            if step.up_sql:
                self._db.execute(step.up_sql)
            if step.up_fn:
                step.up_fn(self._db)

            elapsed_ms = int((time.time() - start_time) * 1000)
            result['execution_time_ms'] = elapsed_ms

            # Record in tracking table
            self._db.execute(
                """INSERT INTO _migrations (version, name, description, checksum, applied_at, execution_time_ms, status)
                   VALUES (?, ?, ?, ?, ?, ?, 'applied')""",
                [step.version, step.name, step.description, step.checksum,
                 datetime.utcnow().isoformat(), elapsed_ms]
            )

            # Update schema version
            self._db.execute(
                "UPDATE _schema_version SET version = ?, updated_at = ? WHERE id = 1",
                [step.version, datetime.utcnow().isoformat()]
            )

            result['success'] = True
            logger.info(f"Applied migration: {step.version} - {step.name} ({elapsed_ms}ms)")

        except Exception as e:
            elapsed_ms = int((time.time() - start_time) * 1000)
            result['execution_time_ms'] = elapsed_ms
            result['error'] = str(e)

            # Record failure
            try:
                self._db.execute(
                    """INSERT INTO _migrations (version, name, description, checksum, applied_at, execution_time_ms, status)
                       VALUES (?, ?, ?, ?, ?, ?, 'failed')""",
                    [step.version, step.name, step.description, step.checksum,
                     datetime.utcnow().isoformat(), elapsed_ms]
                )
            except Exception:
                pass

            logger.error(f"Migration {step.version} failed: {e}")

        return result

    # ── Rollback ──

    def rollback(self, target_version: Optional[str] = None, steps: int = 1, dry_run: bool = False) -> List[Dict[str, Any]]:
        """
        Rollback applied migrations.

        Args:
            target_version: Rollback to this version (exclusive - this version remains applied).
            steps: Number of migrations to rollback (ignored if target_version is set).
            dry_run: If True, only show what would be executed.

        Returns:
            List of rollback results.
        """
        self._ensure_initialized()
        all_steps = {s.version: s for s in self._get_all_steps()}
        applied = self._get_applied()

        if target_version:
            to_rollback = [row for row in applied if row['version'] > target_version]
        else:
            to_rollback = applied[-steps:] if steps <= len(applied) else applied

        to_rollback.reverse()
        results = []

        for record in to_rollback:
            version = record['version']
            step = all_steps.get(version)

            if not step:
                logger.warning(f"No migration step found for version {version}, skipping rollback")
                continue

            result = self._rollback_step(step, dry_run=dry_run)
            results.append(result)

            if not result['success']:
                logger.error(f"Rollback of {version} failed: {result.get('error')}")
                break

        return results

    def _rollback_step(self, step: MigrationStep, dry_run: bool = False) -> Dict[str, Any]:
        """Rollback a single migration step."""
        result = {
            'version': step.version,
            'name': step.name,
            'success': False,
            'dry_run': dry_run,
            'execution_time_ms': 0,
            'error': None,
        }

        if dry_run:
            result['success'] = True
            logger.info(f"[DRY RUN] Would rollback: {step.version} - {step.name}")
            return result

        start_time = time.time()
        try:
            if step.down_sql:
                self._db.execute(step.down_sql)
            if step.down_fn:
                step.down_fn(self._db)

            elapsed_ms = int((time.time() - start_time) * 1000)
            result['execution_time_ms'] = elapsed_ms

            # Mark as rolled back
            self._db.execute(
                "UPDATE _migrations SET status = 'rolled_back' WHERE version = ?",
                [step.version]
            )

            # Update schema version to previous
            previous = self._db.fetch_one(
                "SELECT version FROM _migrations WHERE status = 'applied' ORDER BY version DESC LIMIT 1"
            )
            new_version = previous['version'] if previous else '0'
            self._db.execute(
                "UPDATE _schema_version SET version = ?, updated_at = ? WHERE id = 1",
                [new_version, datetime.utcnow().isoformat()]
            )

            result['success'] = True
            logger.info(f"Rolled back migration: {step.version} - {step.name} ({elapsed_ms}ms)")

        except Exception as e:
            result['execution_time_ms'] = int((time.time() - start_time) * 1000)
            result['error'] = str(e)
            logger.error(f"Rollback of {step.version} failed: {e}")

        return result

    # ── Status ──

    def status(self) -> Dict[str, Any]:
        """Get migration status overview."""
        self._ensure_initialized()
        all_steps = self._get_all_steps()
        applied_versions = self._get_applied_versions()

        schema_version = self._db.fetch_one("SELECT version FROM _schema_version WHERE id = 1")
        current_version = schema_version['version'] if schema_version else '0'

        pending = []
        applied = []
        for step in all_steps:
            if step.version in applied_versions:
                applied.append(step.to_dict())
            else:
                pending.append(step.to_dict())

        return {
            'current_version': current_version,
            'total_migrations': len(all_steps),
            'applied_count': len(applied),
            'pending_count': len(pending),
            'applied': applied,
            'pending': pending,
        }

    def current_version(self) -> str:
        """Get the current schema version."""
        self._ensure_initialized()
        result = self._db.fetch_one("SELECT version FROM _schema_version WHERE id = 1")
        return result['version'] if result else '0'

    def history(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get migration history."""
        self._ensure_initialized()
        return self._db.fetch_all(
            "SELECT * FROM _migrations ORDER BY applied_at DESC LIMIT ?",
            [limit]
        )

    def verify_checksums(self) -> List[Dict[str, Any]]:
        """Verify that applied migrations match their current definitions."""
        self._ensure_initialized()
        all_steps = {s.version: s for s in self._get_all_steps()}
        applied = self._get_applied()
        mismatches = []

        for record in applied:
            step = all_steps.get(record['version'])
            if step and step.checksum != record['checksum']:
                mismatches.append({
                    'version': record['version'],
                    'name': record['name'],
                    'expected_checksum': step.checksum,
                    'applied_checksum': record['checksum'],
                })

        return mismatches

    # ── Data Migrations ──

    def run_data_migration(
        self,
        name: str,
        description: str,
        migrate_fn: Callable[['Database'], None],
        rollback_fn: Optional[Callable[['Database'], None]] = None,
    ) -> Dict[str, Any]:
        """
        Run a data migration (as opposed to schema migration).
        Data migrations transform existing data without changing schema.
        """
        self._ensure_initialized()
        version = f"data_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
        step = MigrationStep(
            version=version,
            name=name,
            description=description,
            up_fn=migrate_fn,
            down_fn=rollback_fn,
        )
        return self._apply_step(step)

    # ── Utility ──

    def create_migration_file(
        self,
        name: str,
        description: str = '',
        up_sql: str = '',
        down_sql: str = '',
    ) -> Path:
        """Create a new migration file."""
        if not self._migrations_dir:
            raise ValueError("No migrations directory configured")

        self._migrations_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.utcnow().strftime('%Y%m%d%H%M%S')
        filename = f"{timestamp}_{name}.py"
        filepath = self._migrations_dir / filename

        content = f'''"""
Migration: {name}
Description: {description}
Created: {datetime.utcnow().isoformat()}
"""

description = "{description}"

# SQL for forward migration
UP_SQL = """
{up_sql}
"""

# SQL for rollback
DOWN_SQL = """
{down_sql}
"""


def migrate(db):
    """Apply the migration."""
    if UP_SQL.strip():
        db.execute(UP_SQL)


def rollback(db):
    """Rollback the migration."""
    if DOWN_SQL.strip():
        db.execute(DOWN_SQL)
'''

        filepath.write_text(content)
        logger.info(f"Created migration file: {filepath}")
        return filepath

    def stamp(self, version: str) -> None:
        """Mark the database as being at a specific version without running migrations."""
        self._ensure_initialized()
        self._db.execute(
            "UPDATE _schema_version SET version = ?, updated_at = ? WHERE id = 1",
            [version, datetime.utcnow().isoformat()]
        )
        logger.info(f"Stamped schema version to: {version}")

    def reset(self) -> None:
        """Reset migration tracking (does not drop tables)."""
        self._ensure_initialized()
        self._db.execute("DELETE FROM _migrations")
        self._db.execute("UPDATE _schema_version SET version = '0', updated_at = ? WHERE id = 1",
                         [datetime.utcnow().isoformat()])
        logger.info("Migration tracking reset")
