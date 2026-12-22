"""Sandboxed .fhr archive upload/download, validation, save/restore, and checkpoint service."""

from __future__ import annotations

import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from api.adapters.backend_adapter import BackendAdapter
from api.exceptions import APIServiceError
from api.schemas.common import CommandExecutionResponse
from api.schemas.persistence import (
    ArchiveMetadataResponse,
    CheckpointConfigRequest,
    CheckpointResponse,
)
from api.services.command_service import CommandService
from veyra_forge.persistence.archive import read_fhr_archive


class PersistenceService:
    def __init__(
        self,
        backend: BackendAdapter,
        command_service: CommandService,
        data_dir: Path,
        max_upload_mb: int = 100,
    ) -> None:
        self._backend = backend
        self._commands = command_service
        self._archives_dir = (data_dir / "archives").resolve()
        self._checkpoints_dir = (data_dir / "checkpoints").resolve()
        self._archives_dir.mkdir(parents=True, exist_ok=True)
        self._checkpoints_dir.mkdir(parents=True, exist_ok=True)
        self._max_upload_bytes = max_upload_mb * 1024 * 1024

    def _safe_archive_path(self, filename: str) -> Path:
        if not filename or "/" in filename or "\\" in filename or ".." in filename:
            raise APIServiceError(
                "Invalid archive filename; path traversal is forbidden",
                status_code=400,
                error_category="PERSISTENCE_ERROR",
                error_code="INVALID_FILENAME",
            )
        if not filename.endswith(".fhr"):
            filename = f"{filename}.fhr"
        resolved = (self._archives_dir / filename).resolve()
        if resolved.parent != self._archives_dir:
            raise APIServiceError(
                "Archive path escapes sandbox directory",
                status_code=400,
                error_category="PERSISTENCE_ERROR",
                error_code="SANDBOX_VIOLATION",
            )
        return resolved

    def inspect_archive(self, path: Path) -> ArchiveMetadataResponse:
        if not path.exists():
            raise APIServiceError(
                f"Archive '{path.name}' not found",
                status_code=404,
                error_category="PERSISTENCE_ERROR",
                error_code="ARCHIVE_NOT_FOUND",
            )
        stat = path.stat()
        created_iso = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
        try:
            loaded = read_fhr_archive(path)
            manifest = loaded.manifest if hasattr(loaded, "manifest") else {}
            versions = loaded.versions if hasattr(loaded, "versions") else {}
            return ArchiveMetadataResponse(
                filename=path.name,
                size_bytes=stat.st_size,
                created_wall_time_iso=str(manifest.get("created_wall_time_iso") or created_iso),
                archive_format_version=str(manifest.get("archive_format_version", "1.0")),
                simulation_id=str(manifest.get("simulation_id", "")),
                run_id=str(manifest.get("run_id", "")),
                committed_tick=int(manifest.get("committed_tick", 0)),
                sim_time_ms=int(manifest.get("sim_time_ms", 0)),
                master_seed=manifest.get("master_seed"),
                required_plugins=dict(versions.get("plugins") or {}),
                checksum_valid=True,
                validation_errors=[],
            )
        except Exception as exc:
            return ArchiveMetadataResponse(
                filename=path.name,
                size_bytes=stat.st_size,
                created_wall_time_iso=created_iso,
                checksum_valid=False,
                validation_errors=[str(exc)],
            )

    def list_archives(self) -> list[ArchiveMetadataResponse]:
        out: list[ArchiveMetadataResponse] = []
        for p in sorted(self._archives_dir.glob("*.fhr"), key=lambda x: x.stat().st_mtime, reverse=True):
            out.append(self.inspect_archive(p))
        return out

    def get_archive_metadata(self, filename: str) -> ArchiveMetadataResponse:
        return self.inspect_archive(self._safe_archive_path(filename))

    def get_download_path(self, filename: str) -> Path:
        p = self._safe_archive_path(filename)
        if not p.exists():
            raise APIServiceError(
                f"Archive '{filename}' not found",
                status_code=404,
                error_category="PERSISTENCE_ERROR",
                error_code="ARCHIVE_NOT_FOUND",
            )
        return p

    def save_uploaded_archive(self, filename: str, raw_bytes: bytes) -> ArchiveMetadataResponse:
        if len(raw_bytes) > self._max_upload_bytes:
            raise APIServiceError(
                "Uploaded archive exceeds maximum size limit",
                status_code=413,
                error_category="PERSISTENCE_ERROR",
                error_code="UPLOAD_TOO_LARGE",
            )
        dest = self._safe_archive_path(filename)
        tmp = dest.with_suffix(".fhr.upload.tmp")
        tmp.write_bytes(raw_bytes)
        try:
            # Validate ZIP and SHA-256 checksums before committing into archives dir
            if not zipfile.is_zipfile(tmp):
                raise APIServiceError(
                    "Uploaded file is not a valid .fhr ZIP archive",
                    status_code=400,
                    error_category="PERSISTENCE_ERROR",
                    error_code="CORRUPT_ARCHIVE",
                )
            read_fhr_archive(tmp)
            tmp.replace(dest)
            return self.inspect_archive(dest)
        except APIServiceError:
            tmp.unlink(missing_ok=True)
            raise
        except Exception as exc:
            tmp.unlink(missing_ok=True)
            raise APIServiceError(
                f"Archive validation failed: {exc}",
                status_code=400,
                error_category="PERSISTENCE_ERROR",
                error_code="INVALID_ARCHIVE",
            )

    async def save_archive(self, filename: str, request_id: Optional[str] = None) -> CommandExecutionResponse:
        dest = self._safe_archive_path(filename)
        return await self._commands.execute("save", {"path": str(dest)}, request_id)

    async def restore_archive(self, filename: str, request_id: Optional[str] = None) -> CommandExecutionResponse:
        dest = self._safe_archive_path(filename)
        if not dest.exists():
            raise APIServiceError(
                f"Archive '{dest.name}' not found",
                status_code=404,
                error_category="PERSISTENCE_ERROR",
                error_code="ARCHIVE_NOT_FOUND",
            )
        meta = self.inspect_archive(dest)
        if not meta.checksum_valid:
            raise APIServiceError(
                f"Refusing to restore invalid archive: {'; '.join(meta.validation_errors)}",
                status_code=400,
                error_category="PERSISTENCE_ERROR",
                error_code="CORRUPT_ARCHIVE",
            )
        return await self._commands.execute("restore", {"path": str(dest)}, request_id)

    def list_checkpoints(self) -> list[CheckpointResponse]:
        cp_dir = self._backend.get_checkpoint_dir()
        if not cp_dir.exists():
            return []
        out: list[CheckpointResponse] = []
        for p in sorted(cp_dir.glob("*.fhr"), key=lambda x: x.stat().st_mtime, reverse=True):
            st = p.stat()
            tick = 0
            try:
                with zipfile.ZipFile(p, "r") as zf:
                    if "manifest.json" in zf.namelist():
                        m = json.loads(zf.read("manifest.json").decode("utf-8"))
                        tick = int(m.get("committed_tick", 0))
            except Exception:
                pass
            out.append(
                CheckpointResponse(
                    filename=p.name,
                    size_bytes=st.st_size,
                    created_wall_time_iso=datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
                    tick=tick,
                )
            )
        return out

    async def checkpoint_now(self, request_id: Optional[str] = None) -> CommandExecutionResponse:
        return await self._commands.execute("checkpoint.now", {}, request_id)

    async def update_checkpoint_config(
        self, body: CheckpointConfigRequest, request_id: Optional[str] = None
    ) -> CommandExecutionResponse:
        args = {}
        if body.interval_ticks is not None:
            args["interval_ticks"] = body.interval_ticks
        if body.max_retained_checkpoints is not None:
            args["max_retained"] = body.max_retained_checkpoints
        return await self._commands.execute("checkpoint.config", args, request_id)
