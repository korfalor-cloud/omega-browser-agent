"""FastAPI web application for Omega Browser Agent dashboard."""

import asyncio
import json
import logging
import os
import secrets
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
SECRET_KEY = os.getenv("DASHBOARD_SECRET_KEY", secrets.token_hex(32))
ADMIN_PASSWORD = os.getenv("DASHBOARD_ADMIN_PASSWORD", "omega-admin")
CORS_ORIGINS = os.getenv("DASHBOARD_CORS_ORIGINS", "*").split(",")
LOG_LEVEL = os.getenv("DASHBOARD_LOG_LEVEL", "INFO")

logging.basicConfig(level=getattr(logging, LOG_LEVEL.upper(), logging.INFO))
logger = logging.getLogger("omega.dashboard")

# ---------------------------------------------------------------------------
# In-memory stores (replace with DB in production)
# ---------------------------------------------------------------------------

workflows_db: Dict[str, Dict[str, Any]] = {}
tasks_db: Dict[str, Dict[str, Any]] = {}
sessions_db: Dict[str, Dict[str, Any]] = {}
logs_db: List[Dict[str, Any]] = []
config_db: Dict[str, Any] = {
    "max_concurrent_tasks": 5,
    "default_timeout": 30,
    "retry_count": 3,
    "log_retention_days": 30,
    "enable_notifications": True,
    "browser_headless": True,
    "proxy_enabled": False,
    "proxy_url": "",
    "user_agent_rotation": True,
}

# Metrics store
metrics_db: Dict[str, Any] = {
    "total_tasks": 0,
    "completed_tasks": 0,
    "failed_tasks": 0,
    "avg_duration_ms": 0.0,
    "uptime_seconds": 0,
    "start_time": time.time(),
    "throughput_history": [],
    "error_rate_history": [],
}

# Auth tokens
active_tokens: Dict[str, datetime] = {}

# WebSocket connections
ws_connections: Set[WebSocket] = set()

# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    password: str


class LoginResponse(BaseModel):
    token: str
    expires_at: str


class WorkflowCreate(BaseModel):
    name: str
    description: str = ""
    steps: List[Dict[str, Any]] = Field(default_factory=list)
    schedule: Optional[str] = None
    enabled: bool = True
    tags: List[str] = Field(default_factory=list)


class WorkflowUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    steps: Optional[List[Dict[str, Any]]] = None
    schedule: Optional[str] = None
    enabled: Optional[bool] = None
    tags: Optional[List[str]] = None


class TaskCreate(BaseModel):
    workflow_id: Optional[str] = None
    name: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    priority: int = 0
    timeout: Optional[int] = None


class TaskUpdate(BaseModel):
    status: Optional[str] = None
    priority: Optional[int] = None
    result: Optional[Dict[str, Any]] = None


class ConfigUpdate(BaseModel):
    config: Dict[str, Any]


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------


def create_token() -> tuple[str, datetime]:
    token = secrets.token_urlsafe(48)
    expires = datetime.utcnow() + timedelta(hours=24)
    active_tokens[token] = expires
    return token, expires


def verify_token(token: Optional[str]) -> bool:
    if not token:
        return False
    prefix = "Bearer "
    if token.startswith(prefix):
        token = token[len(prefix):]
    exp = active_tokens.get(token)
    if exp and datetime.utcnow() < exp:
        return True
    active_tokens.pop(token, None)
    return False


async def require_auth(request: Request) -> str:
    auth = request.headers.get("Authorization", "")
    if not verify_token(auth):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    return auth


# ---------------------------------------------------------------------------
# WebSocket manager
# ---------------------------------------------------------------------------


class ConnectionManager:
    """Manages active WebSocket connections and broadcasts."""

    def __init__(self) -> None:
        self.active: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.add(ws)
        logger.info("WebSocket connected (%d active)", len(self.active))

    def disconnect(self, ws: WebSocket) -> None:
        self.active.discard(ws)
        logger.info("WebSocket disconnected (%d active)", len(self.active))

    async def broadcast(self, message: Dict[str, Any]) -> None:
        payload = json.dumps(message)
        stale: List[WebSocket] = []
        for ws in self.active:
            try:
                await ws.send_text(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.active.discard(ws)


manager = ConnectionManager()

# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Omega Dashboard starting up")
    yield
    logger.info("Omega Dashboard shutting down")


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Omega Browser Agent Dashboard",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files and templates
static_dir = BASE_DIR / "static"
templates_dir = BASE_DIR / "templates"
static_dir.mkdir(parents=True, exist_ok=True)
templates_dir.mkdir(parents=True, exist_ok=True)

app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
templates = Jinja2Templates(directory=str(templates_dir))

# ---------------------------------------------------------------------------
# Auth endpoints
# ---------------------------------------------------------------------------


@app.post("/api/auth/login", response_model=LoginResponse)
async def login(body: LoginRequest, response: Response):
    if body.password != ADMIN_PASSWORD:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid password")
    token, expires = create_token()
    response.set_cookie("omega_token", token, httponly=True, max_age=86400)
    return LoginResponse(token=token, expires_at=expires.isoformat())


@app.post("/api/auth/logout")
async def logout(request: Request):
    auth = request.headers.get("Authorization", "")
    prefix = "Bearer "
    token = auth[len(prefix):] if auth.startswith(prefix) else auth
    active_tokens.pop(token, None)
    return {"status": "ok"}


@app.get("/api/auth/verify")
async def verify(request: Request, _token: str = Depends(require_auth)):
    return {"status": "authenticated"}


# ---------------------------------------------------------------------------
# Workflow endpoints
# ---------------------------------------------------------------------------


@app.get("/api/workflows")
async def list_workflows(
    request: Request,
    enabled: Optional[bool] = None,
    tag: Optional[str] = None,
    search: Optional[str] = None,
    _auth: str = Depends(require_auth),
):
    results = list(workflows_db.values())
    if enabled is not None:
        results = [w for w in results if w["enabled"] == enabled]
    if tag:
        results = [w for w in results if tag in w.get("tags", [])]
    if search:
        q = search.lower()
        results = [w for w in results if q in w["name"].lower() or q in w.get("description", "").lower()]
    return {"workflows": results, "total": len(results)}


@app.post("/api/workflows", status_code=status.HTTP_201_CREATED)
async def create_workflow(body: WorkflowCreate, _auth: str = Depends(require_auth)):
    wf_id = f"wf_{secrets.token_hex(8)}"
    now = datetime.utcnow().isoformat()
    workflow = {
        "id": wf_id,
        "name": body.name,
        "description": body.description,
        "steps": body.steps,
        "schedule": body.schedule,
        "enabled": body.enabled,
        "tags": body.tags,
        "created_at": now,
        "updated_at": now,
        "run_count": 0,
        "last_run": None,
        "status": "idle",
    }
    workflows_db[wf_id] = workflow
    await manager.broadcast({"type": "workflow_created", "data": workflow})
    _add_log("info", f"Workflow created: {body.name}", "workflow", wf_id)
    return workflow


@app.get("/api/workflows/{workflow_id}")
async def get_workflow(workflow_id: str, _auth: str = Depends(require_auth)):
    wf = workflows_db.get(workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return wf


@app.put("/api/workflows/{workflow_id}")
async def update_workflow(workflow_id: str, body: WorkflowUpdate, _auth: str = Depends(require_auth)):
    wf = workflows_db.get(workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    update_data = body.dict(exclude_unset=True)
    wf.update(update_data)
    wf["updated_at"] = datetime.utcnow().isoformat()
    await manager.broadcast({"type": "workflow_updated", "data": wf})
    return wf


@app.delete("/api/workflows/{workflow_id}")
async def delete_workflow(workflow_id: str, _auth: str = Depends(require_auth)):
    if workflow_id not in workflows_db:
        raise HTTPException(status_code=404, detail="Workflow not found")
    del workflows_db[workflow_id]
    await manager.broadcast({"type": "workflow_deleted", "data": {"id": workflow_id}})
    _add_log("info", f"Workflow deleted: {workflow_id}", "workflow", workflow_id)
    return {"status": "deleted"}


@app.post("/api/workflows/{workflow_id}/run")
async def run_workflow(workflow_id: str, _auth: str = Depends(require_auth)):
    wf = workflows_db.get(workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    wf["status"] = "running"
    wf["run_count"] += 1
    wf["last_run"] = datetime.utcnow().isoformat()
    task_id = await _create_task_from_workflow(wf)
    await manager.broadcast({"type": "workflow_started", "data": {"workflow_id": workflow_id, "task_id": task_id}})
    return {"status": "started", "task_id": task_id}


# ---------------------------------------------------------------------------
# Task endpoints
# ---------------------------------------------------------------------------


@app.get("/api/tasks")
async def list_tasks(
    request: Request,
    status_filter: Optional[str] = Query(None, alias="status"),
    workflow_id: Optional[str] = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _auth: str = Depends(require_auth),
):
    results = list(tasks_db.values())
    if status_filter:
        results = [t for t in results if t["status"] == status_filter]
    if workflow_id:
        results = [t for t in results if t.get("workflow_id") == workflow_id]
    results.sort(key=lambda t: t["created_at"], reverse=True)
    total = len(results)
    results = results[offset : offset + limit]
    return {"tasks": results, "total": total, "limit": limit, "offset": offset}


@app.post("/api/tasks", status_code=status.HTTP_201_CREATED)
async def create_task(body: TaskCreate, _auth: str = Depends(require_auth)):
    task_id = f"task_{secrets.token_hex(8)}"
    now = datetime.utcnow().isoformat()
    task = {
        "id": task_id,
        "workflow_id": body.workflow_id,
        "name": body.name,
        "parameters": body.parameters,
        "priority": body.priority,
        "timeout": body.timeout or config_db.get("default_timeout", 30),
        "status": "pending",
        "result": None,
        "error": None,
        "created_at": now,
        "started_at": None,
        "completed_at": None,
        "duration_ms": None,
    }
    tasks_db[task_id] = task
    metrics_db["total_tasks"] += 1
    await manager.broadcast({"type": "task_created", "data": task})
    _add_log("info", f"Task created: {body.name}", "task", task_id)
    return task


@app.get("/api/tasks/{task_id}")
async def get_task(task_id: str, _auth: str = Depends(require_auth)):
    task = tasks_db.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.put("/api/tasks/{task_id}")
async def update_task(task_id: str, body: TaskUpdate, _auth: str = Depends(require_auth)):
    task = tasks_db.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    update_data = body.dict(exclude_unset=True)
    old_status = task["status"]
    task.update(update_data)
    new_status = task.get("status", old_status)
    if new_status != old_status:
        now = datetime.utcnow().isoformat()
        if new_status == "running" and not task.get("started_at"):
            task["started_at"] = now
        elif new_status in ("completed", "failed", "cancelled"):
            task["completed_at"] = now
            if task.get("started_at"):
                start = datetime.fromisoformat(task["started_at"])
                end = datetime.utcnow()
                task["duration_ms"] = (end - start).total_seconds() * 1000
                _update_avg_duration(task["duration_ms"])
            if new_status == "completed":
                metrics_db["completed_tasks"] += 1
            elif new_status == "failed":
                metrics_db["failed_tasks"] += 1
        await manager.broadcast({"type": "task_status_changed", "data": task})
    return task


@app.delete("/api/tasks/{task_id}")
async def cancel_task(task_id: str, _auth: str = Depends(require_auth)):
    task = tasks_db.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task["status"] in ("pending", "running"):
        task["status"] = "cancelled"
        task["completed_at"] = datetime.utcnow().isoformat()
        await manager.broadcast({"type": "task_cancelled", "data": task})
    return {"status": "cancelled"}


# ---------------------------------------------------------------------------
# Log endpoints
# ---------------------------------------------------------------------------


@app.get("/api/logs")
async def list_logs(
    level: Optional[str] = None,
    source: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    _auth: str = Depends(require_auth),
):
    results = list(logs_db)
    if level:
        results = [l for l in results if l["level"] == level]
    if source:
        results = [l for l in results if l["source"] == source]
    if search:
        q = search.lower()
        results = [l for l in results if q in l["message"].lower()]
    results.sort(key=lambda l: l["timestamp"], reverse=True)
    total = len(results)
    results = results[offset : offset + limit]
    return {"logs": results, "total": total}


# ---------------------------------------------------------------------------
# Metrics endpoints
# ---------------------------------------------------------------------------


@app.get("/api/metrics")
async def get_metrics(_auth: str = Depends(require_auth)):
    metrics_db["uptime_seconds"] = time.time() - metrics_db["start_time"]
    running = sum(1 for t in tasks_db.values() if t["status"] == "running")
    pending = sum(1 for t in tasks_db.values() if t["status"] == "pending")
    metrics_db["running_tasks"] = running
    metrics_db["pending_tasks"] = pending
    metrics_db["active_workflows"] = sum(1 for w in workflows_db.values() if w["enabled"])
    total = metrics_db["total_tasks"]
    if total > 0:
        metrics_db["success_rate"] = round(metrics_db["completed_tasks"] / total * 100, 2)
        metrics_db["error_rate"] = round(metrics_db["failed_tasks"] / total * 100, 2)
    else:
        metrics_db["success_rate"] = 0
        metrics_db["error_rate"] = 0
    return metrics_db


@app.get("/api/metrics/throughput")
async def get_throughput(minutes: int = Query(60, ge=1, le=1440), _auth: str = Depends(require_auth)):
    cutoff = datetime.utcnow() - timedelta(minutes=minutes)
    completed = [
        t
        for t in tasks_db.values()
        if t.get("completed_at") and datetime.fromisoformat(t["completed_at"]) > cutoff
    ]
    buckets: Dict[str, int] = {}
    for t in completed:
        key = datetime.fromisoformat(t["completed_at"]).strftime("%Y-%m-%d %H:%M")
        buckets[key] = buckets.get(key, 0) + 1
    return {"throughput": buckets, "period_minutes": minutes}


# ---------------------------------------------------------------------------
# Session endpoints
# ---------------------------------------------------------------------------


@app.get("/api/sessions")
async def list_sessions(_auth: str = Depends(require_auth)):
    return {"sessions": list(sessions_db.values()), "total": len(sessions_db)}


@app.post("/api/sessions")
async def create_session(_auth: str = Depends(require_auth)):
    sid = f"sess_{secrets.token_hex(8)}"
    now = datetime.utcnow().isoformat()
    session = {
        "id": sid,
        "status": "active",
        "created_at": now,
        "last_activity": now,
        "pages_visited": 0,
        "current_url": None,
        "browser": "chromium",
    }
    sessions_db[sid] = session
    await manager.broadcast({"type": "session_created", "data": session})
    return session


@app.get("/api/sessions/{session_id}")
async def get_session(session_id: str, _auth: str = Depends(require_auth)):
    session = sessions_db.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@app.delete("/api/sessions/{session_id}")
async def close_session(session_id: str, _auth: str = Depends(require_auth)):
    session = sessions_db.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    session["status"] = "closed"
    session["closed_at"] = datetime.utcnow().isoformat()
    await manager.broadcast({"type": "session_closed", "data": session})
    return {"status": "closed"}


# ---------------------------------------------------------------------------
# Config endpoints
# ---------------------------------------------------------------------------


@app.get("/api/config")
async def get_config(_auth: str = Depends(require_auth)):
    return {"config": config_db}


@app.put("/api/config")
async def update_config(body: ConfigUpdate, _auth: str = Depends(require_auth)):
    config_db.update(body.config)
    await manager.broadcast({"type": "config_updated", "data": config_db})
    _add_log("info", "Configuration updated", "config", None)
    return {"config": config_db}


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            data = await ws.receive_text()
            try:
                msg = json.loads(data)
                msg_type = msg.get("type", "")
                if msg_type == "ping":
                    await ws.send_text(json.dumps({"type": "pong", "ts": datetime.utcnow().isoformat()}))
                elif msg_type == "subscribe":
                    await ws.send_text(json.dumps({"type": "subscribed", "channel": msg.get("channel")}))
                else:
                    await ws.send_text(json.dumps({"type": "ack", "original": msg}))
            except json.JSONDecodeError:
                await ws.send_text(json.dumps({"type": "error", "message": "Invalid JSON"}))
    except WebSocketDisconnect:
        manager.disconnect(ws)


# ---------------------------------------------------------------------------
# Dashboard page
# ---------------------------------------------------------------------------


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse("index.html", {"request": request, "title": "Omega Dashboard"})


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "uptime_seconds": time.time() - metrics_db["start_time"],
        "version": "1.0.0",
    }


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _add_log(level: str, message: str, source: str, ref_id: Optional[str]) -> None:
    entry = {
        "id": f"log_{secrets.token_hex(6)}",
        "level": level,
        "message": message,
        "source": source,
        "ref_id": ref_id,
        "timestamp": datetime.utcnow().isoformat(),
    }
    logs_db.append(entry)
    # Cap at 5000 entries
    if len(logs_db) > 5000:
        logs_db[:] = logs_db[-5000:]


def _update_avg_duration(duration_ms: float) -> None:
    completed = metrics_db["completed_tasks"]
    if completed <= 1:
        metrics_db["avg_duration_ms"] = duration_ms
    else:
        prev = metrics_db["avg_duration_ms"]
        metrics_db["avg_duration_ms"] = prev + (duration_ms - prev) / completed


async def _create_task_from_workflow(wf: Dict[str, Any]) -> str:
    task_id = f"task_{secrets.token_hex(8)}"
    now = datetime.utcnow().isoformat()
    task = {
        "id": task_id,
        "workflow_id": wf["id"],
        "name": f"Run: {wf['name']}",
        "parameters": {},
        "priority": 0,
        "timeout": config_db.get("default_timeout", 30),
        "status": "pending",
        "result": None,
        "error": None,
        "created_at": now,
        "started_at": None,
        "completed_at": None,
        "duration_ms": None,
    }
    tasks_db[task_id] = task
    metrics_db["total_tasks"] += 1
    return task_id


# ---------------------------------------------------------------------------
# Seed data (dev convenience)
# ---------------------------------------------------------------------------


def _seed_data() -> None:
    """Populate sample data for development."""
    now = datetime.utcnow().isoformat()
    workflows_db["wf_demo1"] = {
        "id": "wf_demo1",
        "name": "Web Scraping Pipeline",
        "description": "Scrape product listings and extract structured data",
        "steps": [
            {"action": "navigate", "url": "https://example.com"},
            {"action": "extract", "selector": ".product-card"},
            {"action": "save", "format": "json"},
        ],
        "schedule": "0 */6 * * *",
        "enabled": True,
        "tags": ["scraping", "production"],
        "created_at": now,
        "updated_at": now,
        "run_count": 42,
        "last_run": now,
        "status": "idle",
    }
    workflows_db["wf_demo2"] = {
        "id": "wf_demo2",
        "name": "Form Automation",
        "description": "Automated form submission and validation",
        "steps": [
            {"action": "navigate", "url": "https://example.com/form"},
            {"action": "fill", "fields": {"name": "test", "email": "test@example.com"}},
            {"action": "click", "selector": "button[type=submit]"},
        ],
        "schedule": None,
        "enabled": True,
        "tags": ["automation"],
        "created_at": now,
        "updated_at": now,
        "run_count": 15,
        "last_run": now,
        "status": "idle",
    }
    _add_log("info", "Dashboard initialized", "system", None)
    _add_log("info", "Seed data loaded", "system", None)


_seed_data()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8080)
