"""Database backup, listing, and restore endpoints (Acceptance Test 20 foundation)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/system/database", tags=["database"])


class BackupRequest(BaseModel):
    label: str | None = "manual"


class RestoreRequest(BaseModel):
    filename: str


@router.get("/backups")
def list_database_backups(request: Request) -> dict:
    db_manager = request.app.state.db_manager
    return {"backups": db_manager.list_backups()}


@router.post("/backup")
def create_database_backup(payload: BackupRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    try:
        info = db_manager.backup_database(label=payload.label)
        return {"status": "backed_up", "backup": info}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/restore")
def restore_database_backup(payload: RestoreRequest, request: Request) -> dict:
    db_manager = request.app.state.db_manager
    try:
        info = db_manager.restore_database(payload.filename)
        return {"status": "restored", "restore": info}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
