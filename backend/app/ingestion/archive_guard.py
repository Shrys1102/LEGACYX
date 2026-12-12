"""Security-hardened archive validation and safe extraction for untrusted COBOL uploads."""

from __future__ import annotations

import hashlib
import io
import stat
import zipfile
from dataclasses import dataclass
from pathlib import Path

from app.core.exceptions import UnsafeUploadError
from app.core.security import resolve_within_root, validate_file_extension


@dataclass(frozen=True)
class ExtractedFileRecord:
    """Metadata for a safely extracted legacy file."""

    relative_path: str
    resolved_path: Path
    size_bytes: int
    sha256: str


def safe_extract_zip(
    *,
    archive_bytes: bytes,
    target_dir: Path,
    allowed_extensions: list[str],
    max_archive_bytes: int,
    max_files: int,
) -> list[ExtractedFileRecord]:
    """Validate and safely extract an untrusted ZIP archive inside target_dir."""
    if len(archive_bytes) > max_archive_bytes:
        raise UnsafeUploadError(
            f"Archive size ({len(archive_bytes)} bytes) exceeds limit ({max_archive_bytes} bytes).",
            error_code="ARCHIVE_TOO_LARGE",
        )

    if not zipfile.is_zipfile(io.BytesIO(archive_bytes)):
        raise UnsafeUploadError("Uploaded payload is not a valid ZIP archive.", error_code="INVALID_ARCHIVE")

    target_dir.mkdir(parents=True, exist_ok=True)
    extracted: list[ExtractedFileRecord] = []
    total_uncompressed = 0

    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as zf:
        file_infos = [info for info in zf.infolist() if not info.is_dir()]
        if len(file_infos) > max_files:
            raise UnsafeUploadError(
                f"Archive contains {len(file_infos)} files, exceeding limit of {max_files}.",
                error_code="TOO_MANY_FILES",
            )

        for info in file_infos:
            # Reject POSIX symlinks encoded in external_attr
            unix_mode = info.external_attr >> 16
            if stat.S_ISLNK(unix_mode):
                raise UnsafeUploadError(
                    f"Symbolic links are forbidden in archives: '{info.filename}'",
                    error_code="SYMLINK_FORBIDDEN",
                )

            normalized_rel = info.filename.replace("\\", "/")
            dest_path = resolve_within_root(target_dir, normalized_rel)
            validate_file_extension(dest_path.name, allowed_extensions)

            total_uncompressed += info.file_size
            if total_uncompressed > max_archive_bytes:
                raise UnsafeUploadError(
                    "Uncompressed archive payload exceeds maximum allowed storage size.",
                    error_code="ARCHIVE_BOMB_DETECTED",
                )

            data = zf.read(info.filename)
            if len(data) > max_archive_bytes:
                raise UnsafeUploadError(
                    f"File '{info.filename}' exceeds maximum allowed size.",
                    error_code="FILE_TOO_LARGE",
                )

            dest_path.parent.mkdir(parents=True, exist_ok=True)
            dest_path.write_bytes(data)

            digest = hashlib.sha256(data).hexdigest()
            extracted.append(
                ExtractedFileRecord(
                    relative_path=normalized_rel,
                    resolved_path=dest_path,
                    size_bytes=len(data),
                    sha256=digest,
                )
            )

    return extracted
