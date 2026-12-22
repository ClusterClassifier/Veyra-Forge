"""Persistence archive management, browser upload/download, and checkpoint routes."""

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse

from api.dependencies import get_persistence_service, get_request_id, require_lan_auth
from api.schemas.common import CommandExecutionResponse
from api.schemas.persistence import (
    ArchiveMetadataResponse,
    CheckpointConfigRequest,
    CheckpointResponse,
    RestoreArchiveRequest,
    SaveArchiveRequest,
)

router = APIRouter(prefix="/api/v1/persistence", tags=["persistence"])


@router.get("/archives", response_model=list[ArchiveMetadataResponse])
def list_archives(pers=Depends(get_persistence_service)) -> list[ArchiveMetadataResponse]:
    return pers.list_archives()


@router.get("/archives/{filename}/metadata", response_model=ArchiveMetadataResponse)
def archive_metadata(filename: str, pers=Depends(get_persistence_service)) -> ArchiveMetadataResponse:
    return pers.get_archive_metadata(filename)


@router.post("/save", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def save_archive(
    body: SaveArchiveRequest,
    pers=Depends(get_persistence_service),
    rid: str = Depends(get_request_id),
):
    return await pers.save_archive(body.filename, rid)


@router.post("/restore", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def restore_archive(
    body: RestoreArchiveRequest,
    pers=Depends(get_persistence_service),
    rid: str = Depends(get_request_id),
):
    return await pers.restore_archive(body.filename, rid)


@router.post("/upload", response_model=ArchiveMetadataResponse, dependencies=[Depends(require_lan_auth)])
async def upload_archive(
    file: UploadFile = File(...),
    pers=Depends(get_persistence_service),
) -> ArchiveMetadataResponse:
    raw = await file.read()
    return pers.save_uploaded_archive(file.filename or "uploaded.fhr", raw)


@router.get("/download/{filename}")
def download_archive(filename: str, pers=Depends(get_persistence_service)):
    path = pers.get_download_path(filename)
    return FileResponse(
        path=str(path),
        media_type="application/octet-stream",
        filename=path.name,
    )


@router.get("/checkpoints", response_model=list[CheckpointResponse])
def list_checkpoints(pers=Depends(get_persistence_service)) -> list[CheckpointResponse]:
    return pers.list_checkpoints()


@router.post("/checkpoints/now", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def checkpoint_now(pers=Depends(get_persistence_service), rid: str = Depends(get_request_id)):
    return await pers.checkpoint_now(rid)


@router.post("/checkpoints/config", response_model=CommandExecutionResponse, dependencies=[Depends(require_lan_auth)])
async def checkpoint_config(
    body: CheckpointConfigRequest,
    pers=Depends(get_persistence_service),
    rid: str = Depends(get_request_id),
):
    return await pers.update_checkpoint_config(body, rid)
