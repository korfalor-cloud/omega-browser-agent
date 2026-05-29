"""API route helpers for the Omega Browser Agent dashboard.

This module provides supplemental route utilities and schema definitions.
The primary routes are registered directly on the FastAPI ``app`` in
``app.py``; this module is imported by ``app.py`` when advanced
routing helpers are needed.
"""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Shared router (imported by app.py when needed)
# ---------------------------------------------------------------------------

router = APIRouter(prefix="/api/v2", tags=["v2"])


# ---------------------------------------------------------------------------
# Response envelope
# ---------------------------------------------------------------------------


class ApiResponse(BaseModel):
    success: bool = True
    data: Any = None
    error: Optional[str] = None
    meta: Optional[Dict[str, Any]] = None


def ok(data: Any = None, meta: Optional[Dict[str, Any]] = None) -> ApiResponse:
    return ApiResponse(success=True, data=data, meta=meta)


def fail(error: str, meta: Optional[Dict[str, Any]] = None) -> ApiResponse:
    return ApiResponse(success=False, error=error, meta=meta)


# ---------------------------------------------------------------------------
# Workflow routes
# ---------------------------------------------------------------------------


@router.get("/workflows", response_model=ApiResponse)
async def v2_list_workflows(
    search: Optional[str] = None,
    tag: Optional[str] = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
):
    """List workflows with pagination and filtering."""
    from .app import workflows_db

    results = list(workflows_db.values())
    if tag:
        results = [w for w in results if tag in w.get("tags", [])]
    if search:
        q = search.lower()
        results = [w for w in results if q in w["name"].lower() or q in w.get("description", "").lower()]

    total = len(results)
    start = (page - 1) * per_page
    page_data = results[start : start + per_page]
    return ok(
        data=page_data,
        meta={"total": total, "page": page, "per_page": per_page, "pages": max(1, -(-total // per_page))},
    )


@router.post("/workflows", response_model=ApiResponse)
async def v2_create_workflow(body: Dict[str, Any]):
    """Create a workflow with flexible schema."""
    from .app import workflows_db, manager, _add_log

    wf_id = f"wf_{secrets.token_hex(8)}"
    now = datetime.utcnow().isoformat()
    workflow = {
        "id": wf_id,
        "name": body.get("name", "Untitled"),
        "description": body.get("description", ""),
        "steps": body.get("steps", []),
        "schedule": body.get("schedule"),
        "enabled": body.get("enabled", True),
        "tags": body.get("tags", []),
        "created_at": now,
        "updated_at": now,
        "run_count": 0,
        "last_run": None,
        "status": "idle",
    }
    workflows_db[wf_id] = workflow
    await manager.broadcast({"type": "workflow_created", "data": workflow})
    _add_log("info", f"Workflow created: {workflow['name']}", "workflow", wf_id)
    return ok(data=workflow)


@router.get("/workflows/{workflow_id}", response_model=ApiResponse)
async def v2_get_workflow(workflow_id: str):
    from .app import workflows_db

    wf = workflows_db.get(workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return ok(data=wf)


@router.put("/workflows/{workflow_id}", response_model=ApiResponse)
async def v2_update_workflow(workflow_id: str, body: Dict[str, Any]):
    from .app import workflows_db, manager

    wf = workflows_db.get(workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    for key in ("name", "description", "steps", "schedule", "enabled", "tags"):
        if key in body:
            wf[key] = body[key]
    wf["updated_at"] = datetime.utcnow().isoformat()
    await manager.broadcast({"type": "workflow_updated", "data": wf})
    return ok(data=wf)


@router.delete("/workflows/{workflow_id}", response_model=ApiResponse)
async def v2_delete_workflow(workflow_id: str):
    from .app import workflows_db, manager, _add_log

    if workflow_id not in workflows_db:
        raise HTTPException(status_code=404, detail="Workflow not found")
    del workflows_db[workflow_id]
    await manager.broadcast({"type": "workflow_deleted", "data": {"id": workflow_id}})
    _add_log("info", f"Workflow deleted: {workflow_id}", "workflow", workflow_id)
    return ok()


# ---------------------------------------------------------------------------
# Task routes
# ---------------------------------------------------------------------------


@router.get("/tasks", response_model=ApiResponse)
async def v2_list_tasks(
    status_filter: Optional[str] = Query(None, alias="status"),
    workflow_id: Optional[str] = None,
    sort_by: str = Query("created_at", regex="^(created_at|priority|status)$"),
    order: str = Query("desc", regex="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=200),
):
    from .app import tasks_db

    results = list(tasks_db.values())
    if status_filter:
        results = [t for t in results if t["status"] == status_filter]
    if workflow_id:
        results = [t for t in results if t.get("workflow_id") == workflow_id]

    results.sort(key=lambda t: t.get(sort_by, ""), reverse=(order == "desc"))
    total = len(results)
    start = (page - 1) * per_page
    page_data = results[start : start + per_page]
    return ok(
        data=page_data,
        meta={"total": total, "page": page, "per_page": per_page},
    )


@router.post("/tasks", response_model=ApiResponse)
async def v2_create_task(body: Dict[str, Any]):
    from .app import tasks_db, metrics_db, manager, _add_log

    task_id = f"task_{secrets.token_hex(8)}"
    now = datetime.utcnow().isoformat()
    task = {
        "id": task_id,
        "workflow_id": body.get("workflow_id"),
        "name": body.get("name", "Unnamed task"),
        "parameters": body.get("parameters", {}),
        "priority": body.get("priority", 0),
        "timeout": body.get("timeout", 30),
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
    _add_log("info", f"Task created: {task['name']}", "task", task_id)
    return ok(data=task)


@router.get("/tasks/{task_id}", response_model=ApiResponse)
async def v2_get_task(task_id: str):
    from .app import tasks_db

    task = tasks_db.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return ok(data=task)


@router.put("/tasks/{task_id}", response_model=ApiResponse)
async def v2_update_task(task_id: str, body: Dict[str, Any]):
    from .app import tasks_db, metrics_db, manager

    task = tasks_db.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    for key in ("status", "priority", "result", "error"):
        if key in body:
            task[key] = body[key]
    now = datetime.utcnow().isoformat()
    new_status = task["status"]
    if new_status == "running" and not task.get("started_at"):
        task["started_at"] = now
    elif new_status in ("completed", "failed", "cancelled"):
        task["completed_at"] = now
        if task.get("started_at"):
            from datetime import timedelta
            start = datetime.fromisoformat(task["started_at"])
            task["duration_ms"] = (datetime.utcnow() - start).total_seconds() * 1000
        if new_status == "completed":
            metrics_db["completed_tasks"] += 1
        elif new_status == "failed":
            metrics_db["failed_tasks"] += 1
    await manager.broadcast({"type": "task_status_changed", "data": task})
    return ok(data=task)


# ---------------------------------------------------------------------------
# Log routes
# ---------------------------------------------------------------------------


@router.get("/logs", response_model=ApiResponse)
async def v2_list_logs(
    level: Optional[str] = None,
    source: Optional[str] = None,
    search: Optional[str] = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=500),
):
    from .app import logs_db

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
    start = (page - 1) * per_page
    page_data = results[start : start + per_page]
    return ok(
        data=page_data,
        meta={"total": total, "page": page, "per_page": per_page},
    )


@router.get("/logs/stats", response_model=ApiResponse)
async def v2_log_stats():
    from .app import logs_db

    levels: Dict[str, int] = {}
    sources: Dict[str, int] = {}
    for entry in logs_db:
        levels[entry["level"]] = levels.get(entry["level"], 0) + 1
        sources[entry["source"]] = sources.get(entry["source"], 0) + 1
    return ok(data={"levels": levels, "sources": sources, "total": len(logs_db)})


# ---------------------------------------------------------------------------
# Metrics routes
# ---------------------------------------------------------------------------


@router.get("/metrics", response_model=ApiResponse)
async def v2_metrics():
    from .app import metrics_db, tasks_db, workflows_db

    metrics_db["running_tasks"] = sum(1 for t in tasks_db.values() if t["status"] == "running")
    metrics_db["pending_tasks"] = sum(1 for t in tasks_db.values() if t["status"] == "pending")
    metrics_db["active_workflows"] = sum(1 for w in workflows_db.values() if w["enabled"])
    return ok(data=metrics_db)


@router.get("/metrics/tasks", response_model=ApiResponse)
async def v2_task_metrics():
    from .app import tasks_db

    by_status: Dict[str, int] = {}
    by_workflow: Dict[str, int] = {}
    durations: List[float] = []
    for t in tasks_db.values():
        by_status[t["status"]] = by_status.get(t["status"], 0) + 1
        wf = t.get("workflow_id") or "standalone"
        by_workflow[wf] = by_workflow.get(wf, 0) + 1
        if t.get("duration_ms") is not None:
            durations.append(t["duration_ms"])
    avg_duration = sum(durations) / len(durations) if durations else 0
    return ok(
        data={
            "by_status": by_status,
            "by_workflow": by_workflow,
            "avg_duration_ms": round(avg_duration, 2),
            "total": len(tasks_db),
        }
    )


# ---------------------------------------------------------------------------
# Session routes
# ---------------------------------------------------------------------------


@router.get("/sessions", response_model=ApiResponse)
async def v2_list_sessions():
    from .app import sessions_db

    return ok(data=list(sessions_db.values()), meta={"total": len(sessions_db)})


@router.post("/sessions", response_model=ApiResponse)
async def v2_create_session():
    from .app import sessions_db, manager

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
    return ok(data=session)


@router.delete("/sessions/{session_id}", response_model=ApiResponse)
async def v2_close_session(session_id: str):
    from .app import sessions_db, manager

    session = sessions_db.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    session["status"] = "closed"
    session["closed_at"] = datetime.utcnow().isoformat()
    await manager.broadcast({"type": "session_closed", "data": session})
    return ok()


# ---------------------------------------------------------------------------
# Config routes
# ---------------------------------------------------------------------------


@router.get("/config", response_model=ApiResponse)
async def v2_get_config():
    from .app import config_db

    return ok(data=config_db)


@router.put("/config", response_model=ApiResponse)
async def v2_update_config(body: Dict[str, Any]):
    from .app import config_db, manager, _add_log

    config_db.update(body.get("config", body))
    await manager.broadcast({"type": "config_updated", "data": config_db})
    _add_log("info", "Configuration updated via API", "config", None)
    return ok(data=config_db)
