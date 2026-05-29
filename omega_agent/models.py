"""
Data Models for Omega Browser Agent

Provides ORM-style models for all persistent entities with serialization,
validation, and schema definition support.
"""

import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Type, TypeVar, get_type_hints

T = TypeVar('T', bound='BaseModel')


class Field:
    """Represents a model field with type info and constraints."""

    def __init__(
        self,
        field_type: str = 'TEXT',
        primary_key: bool = False,
        nullable: bool = True,
        default: Any = None,
        unique: bool = False,
        index: bool = False,
        max_length: Optional[int] = None,
        foreign_key: Optional[str] = None,
    ):
        self.field_type = field_type
        self.primary_key = primary_key
        self.nullable = nullable
        self.default = default
        self.unique = unique
        self.index = index
        self.max_length = max_length
        self.foreign_key = foreign_key
        self.name: Optional[str] = None

    def to_sql_column(self) -> str:
        parts = [self.name, self.field_type]
        if self.primary_key:
            parts.append('PRIMARY KEY')
        if not self.nullable and not self.primary_key:
            parts.append('NOT NULL')
        if self.unique and not self.primary_key:
            parts.append('UNIQUE')
        if self.default is not None:
            if callable(self.default):
                pass
            elif isinstance(self.default, str):
                parts.append(f"DEFAULT '{self.default}'")
            else:
                parts.append(f"DEFAULT {self.default}")
        if self.foreign_key:
            parts.append(f"REFERENCES {self.foreign_key}")
        return ' '.join(parts)


class IntegerField(Field):
    def __init__(self, **kwargs):
        super().__init__(field_type='INTEGER', **kwargs)


class TextField(Field):
    def __init__(self, **kwargs):
        super().__init__(field_type='TEXT', **kwargs)


class BlobField(Field):
    def __init__(self, **kwargs):
        super().__init__(field_type='BLOB', **kwargs)


class RealField(Field):
    def __init__(self, **kwargs):
        super().__init__(field_type='REAL', **kwargs)


class BooleanField(Field):
    def __init__(self, **kwargs):
        super().__init__(field_type='INTEGER', **kwargs)


class DateTimeField(Field):
    def __init__(self, **kwargs):
        super().__init__(field_type='TEXT', **kwargs)


class JSONField(Field):
    def __init__(self, **kwargs):
        super().__init__(field_type='TEXT', **kwargs)


class UUIDField(Field):
    def __init__(self, **kwargs):
        kwargs.setdefault('default', lambda: str(uuid.uuid4()))
        super().__init__(field_type='TEXT', **kwargs)


class ModelMeta(type):
    """Metaclass that collects fields from model definitions."""

    def __new__(mcs, name, bases, namespace):
        fields = {}
        for base in bases:
            if hasattr(base, '_fields'):
                fields.update(base._fields)

        for key, value in namespace.items():
            if isinstance(value, Field):
                value.name = key
                fields[key] = value

        namespace['_fields'] = fields
        namespace['_table_name'] = namespace.get('_table_name', name.lower() + 's')

        cls = super().__new__(mcs, name, bases, namespace)
        return cls


class BaseModel(metaclass=ModelMeta):
    """Base model with serialization, validation, and schema support."""

    _table_name: str = ''
    _fields: Dict[str, Field] = {}

    id = IntegerField(primary_key=True)

    def __init__(self, **kwargs):
        self._data: Dict[str, Any] = {}
        for field_name, field in self._fields.items():
            if field_name in kwargs:
                self._data[field_name] = kwargs[field_name]
            elif field.default is not None:
                self._data[field_name] = field.default() if callable(field.default) else field.default
            else:
                self._data[field_name] = None

    def __getattr__(self, name: str) -> Any:
        if name.startswith('_'):
            raise AttributeError(name)
        if name in self._data:
            return self._data[name]
        raise AttributeError(f"'{type(self).__name__}' has no field '{name}'")

    def __setattr__(self, name: str, value: Any):
        if name.startswith('_') or name not in getattr(self, '_fields', {}):
            object.__setattr__(self, name, value)
        else:
            self._data[name] = value

    def to_dict(self) -> Dict[str, Any]:
        result = {}
        for field_name in self._fields:
            value = self._data.get(field_name)
            if isinstance(value, datetime):
                result[field_name] = value.isoformat()
            elif isinstance(value, (dict, list)):
                result[field_name] = json.dumps(value)
            else:
                result[field_name] = value
        return result

    @classmethod
    def from_dict(cls: Type[T], data: Dict[str, Any]) -> T:
        processed = {}
        for field_name, field in cls._fields.items():
            if field_name in data:
                value = data[field_name]
                if isinstance(field, DateTimeField) and isinstance(value, str):
                    try:
                        value = datetime.fromisoformat(value)
                    except ValueError:
                        pass
                elif isinstance(field, JSONField) and isinstance(value, str):
                    try:
                        value = json.loads(value)
                    except (json.JSONDecodeError, TypeError):
                        pass
                elif isinstance(field, BooleanField):
                    value = bool(value)
                processed[field_name] = value
        return cls(**processed)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), default=str)

    @classmethod
    def from_json(cls: Type[T], json_str: str) -> T:
        return cls.from_dict(json.loads(json_str))

    def validate(self) -> List[str]:
        errors = []
        for field_name, field in self._fields.items():
            value = self._data.get(field_name)
            if not field.nullable and value is None and not field.primary_key:
                errors.append(f"{field_name} cannot be null")
            if field.max_length and isinstance(value, str) and len(value) > field.max_length:
                errors.append(f"{field_name} exceeds max length {field.max_length}")
        return errors

    @classmethod
    def get_create_table_sql(cls) -> str:
        columns = []
        for field in cls._fields.values():
            columns.append(f"    {field.to_sql_column()}")
        return f"CREATE TABLE IF NOT EXISTS {cls._table_name} (\n" + ",\n".join(columns) + "\n)"

    @classmethod
    def get_indexes_sql(cls) -> List[str]:
        indexes = []
        for field_name, field in cls._fields.items():
            if field.index and not field.primary_key:
                idx_name = f"idx_{cls._table_name}_{field_name}"
                indexes.append(
                    f"CREATE INDEX IF NOT EXISTS {idx_name} ON {cls._table_name} ({field_name})"
                )
        return indexes

    @classmethod
    def get_unique_constraints_sql(cls) -> List[str]:
        constraints = []
        for field_name, field in cls._fields.items():
            if field.unique and not field.primary_key:
                idx_name = f"uniq_{cls._table_name}_{field_name}"
                constraints.append(
                    f"CREATE UNIQUE INDEX IF NOT EXISTS {idx_name} ON {cls._table_name} ({field_name})"
                )
        return constraints

    def __repr__(self):
        pk = self._data.get('id', '?')
        return f"<{type(self).__name__} id={pk}>"


# ─── Concrete Models ─────────────────────────────────────────────────────────


class Workflow(BaseModel):
    """Represents an automated workflow."""

    _table_name = 'workflows'

    id = IntegerField(primary_key=True)
    uuid = UUIDField(nullable=False, unique=True)
    name = TextField(nullable=False, max_length=255)
    description = TextField(nullable=True)
    status = TextField(nullable=False, default='draft')  # draft, active, paused, completed, failed
    steps_json = JSONField(nullable=True)
    variables_json = JSONField(nullable=True)
    tags = JSONField(nullable=True)
    priority = IntegerField(default=0)
    max_retries = IntegerField(default=3)
    timeout_seconds = IntegerField(default=3600)
    schedule_cron = TextField(nullable=True)
    last_run_at = DateTimeField(nullable=True)
    next_run_at = DateTimeField(nullable=True)
    run_count = IntegerField(default=0)
    error_message = TextField(nullable=True)
    created_by = TextField(nullable=True, max_length=128)
    created_at = DateTimeField(nullable=False, default=lambda: datetime.utcnow().isoformat())
    updated_at = DateTimeField(nullable=False, default=lambda: datetime.utcnow().isoformat())


class Task(BaseModel):
    """Represents a unit of work within a workflow."""

    _table_name = 'tasks'

    id = IntegerField(primary_key=True)
    uuid = UUIDField(nullable=False, unique=True)
    workflow_id = IntegerField(nullable=True, foreign_key='workflows(id)')
    name = TextField(nullable=False, max_length=255)
    task_type = TextField(nullable=False, max_length=64)  # navigate, click, extract, wait, screenshot, script
    status = TextField(nullable=False, default='pending')  # pending, running, completed, failed, skipped, cancelled
    input_data = JSONField(nullable=True)
    output_data = JSONField(nullable=True)
    error_message = TextField(nullable=True)
    retry_count = IntegerField(default=0)
    max_retries = IntegerField(default=3)
    priority = IntegerField(default=0)
    depends_on = JSONField(nullable=True)  # list of task UUIDs
    started_at = DateTimeField(nullable=True)
    completed_at = DateTimeField(nullable=True)
    duration_ms = IntegerField(nullable=True)
    created_at = DateTimeField(nullable=False, default=lambda: datetime.utcnow().isoformat())
    updated_at = DateTimeField(nullable=False, default=lambda: datetime.utcnow().isoformat())


class Session(BaseModel):
    """Represents a browser session."""

    _table_name = 'sessions'

    id = IntegerField(primary_key=True)
    uuid = UUIDField(nullable=False, unique=True)
    name = TextField(nullable=True, max_length=255)
    status = TextField(nullable=False, default='active')  # active, idle, closed, expired
    browser_type = TextField(nullable=False, default='chromium', max_length=32)
    url = TextField(nullable=True)
    viewport_width = IntegerField(default=1280)
    viewport_height = IntegerField(default=720)
    user_agent = TextField(nullable=True)
    proxy_config = JSONField(nullable=True)
    cookies = JSONField(nullable=True)
    local_storage = JSONField(nullable=True)
    session_storage = JSONField(nullable=True)
    metadata = JSONField(nullable=True)
    page_count = IntegerField(default=0)
    action_count = IntegerField(default=0)
    error_count = IntegerField(default=0)
    last_activity_at = DateTimeField(nullable=True)
    expires_at = DateTimeField(nullable=True)
    closed_at = DateTimeField(nullable=True)
    created_at = DateTimeField(nullable=False, default=lambda: datetime.utcnow().isoformat())
    updated_at = DateTimeField(nullable=False, default=lambda: datetime.utcnow().isoformat())


class Extraction(BaseModel):
    """Represents extracted data from a page."""

    _table_name = 'extractions'

    id = IntegerField(primary_key=True)
    uuid = UUIDField(nullable=False, unique=True)
    session_id = IntegerField(nullable=True, foreign_key='sessions(id)')
    task_id = IntegerField(nullable=True, foreign_key='tasks(id)')
    url = TextField(nullable=False)
    extraction_type = TextField(nullable=False, max_length=64)  # text, table, list, structured, price, contact
    selector = TextField(nullable=True)
    data = JSONField(nullable=True)
    raw_html = TextField(nullable=True)
    confidence = RealField(default=0.0)
    field_count = IntegerField(default=0)
    page_title = TextField(nullable=True)
    status = TextField(nullable=False, default='pending')  # pending, validated, rejected
    validated_at = DateTimeField(nullable=True)
    created_at = DateTimeField(nullable=False, default=lambda: datetime.utcnow().isoformat())


class Log(BaseModel):
    """Represents a log entry for audit and debugging."""

    _table_name = 'logs'

    id = IntegerField(primary_key=True)
    uuid = UUIDField(nullable=False, unique=True)
    level = TextField(nullable=False, default='INFO', max_length=16)  # DEBUG, INFO, WARNING, ERROR, CRITICAL
    source = TextField(nullable=False, max_length=128)
    message = TextField(nullable=False)
    details = JSONField(nullable=True)
    session_id = IntegerField(nullable=True, foreign_key='sessions(id)')
    task_id = IntegerField(nullable=True, foreign_key='tasks(id)')
    workflow_id = IntegerField(nullable=True, foreign_key='workflows(id)')
    stack_trace = TextField(nullable=True)
    duration_ms = IntegerField(nullable=True)
    tags = JSONField(nullable=True)
    created_at = DateTimeField(nullable=False, default=lambda: datetime.utcnow().isoformat())


class User(BaseModel):
    """Represents a system user."""

    _table_name = 'users'

    id = IntegerField(primary_key=True)
    uuid = UUIDField(nullable=False, unique=True)
    username = TextField(nullable=False, unique=True, max_length=64)
    email = TextField(nullable=False, unique=True, max_length=255)
    display_name = TextField(nullable=True, max_length=128)
    password_hash = TextField(nullable=False)
    role = TextField(nullable=False, default='user', max_length=32)  # admin, operator, user, viewer
    is_active = BooleanField(default=True)
    preferences = JSONField(nullable=True)
    api_key = TextField(nullable=True, unique=True, max_length=128)
    last_login_at = DateTimeField(nullable=True)
    login_count = IntegerField(default=0)
    failed_login_count = IntegerField(default=0)
    locked_until = DateTimeField(nullable=True)
    created_at = DateTimeField(nullable=False, default=lambda: datetime.utcnow().isoformat())
    updated_at = DateTimeField(nullable=False, default=lambda: datetime.utcnow().isoformat())


# Registry for all models
MODEL_REGISTRY: Dict[str, Type[BaseModel]] = {
    'workflows': Workflow,
    'tasks': Task,
    'sessions': Session,
    'extractions': Extraction,
    'logs': Log,
    'users': User,
}


def get_all_models() -> List[Type[BaseModel]]:
    return list(MODEL_REGISTRY.values())


def get_model_by_name(name: str) -> Optional[Type[BaseModel]]:
    return MODEL_REGISTRY.get(name)
