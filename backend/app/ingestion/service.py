"""COBOL source ingestion service: validation, hashing, deduplication, and classification."""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.exceptions import UnsafeUploadError
from app.core.security import resolve_within_root, validate_file_extension
from app.ingestion.archive_guard import safe_extract_zip
from app.ingestion.format_detector import (
    FormatDetectionResult,
    LineMetrics,
    SourceFormat,
    compute_line_metrics,
    decode_source_bytes,
    detect_cobol_format,
)

_PROGRAM_ID_RE = re.compile(r"\bPROGRAM-ID\s*\.?\s*([A-Z0-9][A-Z0-9_-]*)", re.IGNORECASE)
_PROC_DIV_RE = re.compile(r"\bPROCEDURE\s+DIVISION\b", re.IGNORECASE)
_LINKAGE_RE = re.compile(r"\bLINKAGE\s+SECTION\b", re.IGNORECASE)
_USING_PROC_RE = re.compile(r"\bPROCEDURE\s+DIVISION\s+USING\b", re.IGNORECASE)
_EXIT_PROG_RE = re.compile(r"\bEXIT\s+PROGRAM\b", re.IGNORECASE)
_STOP_RUN_RE = re.compile(r"\bSTOP\s+RUN\b", re.IGNORECASE)


@dataclass(frozen=True)
class IncomingUploadFile:
    """Raw uploaded file payload before validation."""

    filename: str
    content: bytes


@dataclass(frozen=True)
class IngestedFileMetadata:
    """Immutable metadata produced for each safely ingested COBOL source."""

    relative_path: str
    original_filename: str
    storage_relpath: str
    resolved_path: Path
    classification: str  # "PROGRAM" | "COPYBOOK"
    is_probable_main_program: bool
    program_id_hint: str | None
    source_format: SourceFormat
    format_detection_method: str
    encoding: str
    size_bytes: int
    sha256: str
    is_duplicate_content: bool
    duplicate_of_path: str | None
    line_metrics: LineMetrics


@dataclass(frozen=True)
class IngestionBatchResult:
    """Result of ingesting one or more COBOL files or ZIP archives."""

    files: list[IngestedFileMetadata]
    manifest_sha256: str
    duplicate_files_detected: int
    programs_count: int
    copybooks_count: int


def classify_cobol_source(relative_path: str, text: str) -> tuple[str, bool, str | None]:
    """Classify a COBOL artifact into PROGRAM or COPYBOOK and infer probable main program."""
    suffix = Path(relative_path).suffix.lower()
    prog_match = _PROGRAM_ID_RE.search(text)
    program_id_hint = prog_match.group(1).upper() if prog_match else None

    if suffix == ".cpy" or (program_id_hint is None and not _PROC_DIV_RE.search(text)):
        return "COPYBOOK", False, program_id_hint

    has_stop_run = bool(_STOP_RUN_RE.search(text))
    has_subprogram_markers = bool(
        _LINKAGE_RE.search(text) or _USING_PROC_RE.search(text) or _EXIT_PROG_RE.search(text)
    )
    is_probable_main = bool(_PROC_DIV_RE.search(text)) and (has_stop_run or not has_subprogram_markers)
    return "PROGRAM", is_probable_main, program_id_hint


class IngestionService:
    """Safely ingests COBOL files and ZIP archives without executing untrusted source."""

    @staticmethod
    def ingest_uploads(
        *,
        project_id: uuid.UUID,
        uploads: list[IncomingUploadFile],
        upload_root: Path,
        allowed_extensions: list[str],
        max_upload_bytes: int,
        max_archive_files: int,
        requested_format: str = "auto",
        existing_hashes: dict[str, str] | None = None,
        existing_paths: set[str] | None = None,
    ) -> IngestionBatchResult:
        if not uploads:
            raise UnsafeUploadError("No source files or archives were provided.", error_code="EMPTY_UPLOAD")

        project_raw_dir = upload_root / str(project_id) / "raw"
        project_raw_dir.mkdir(parents=True, exist_ok=True)

        seen_hashes: dict[str, str] = dict(existing_hashes or {})
        seen_paths: set[str] = set(existing_paths or set())
        ingested: list[IngestedFileMetadata] = []
        duplicate_count = 0

        total_incoming_bytes = sum(len(item.content) for item in uploads)
        if total_incoming_bytes > max_upload_bytes:
            raise UnsafeUploadError(
                f"Total upload size ({total_incoming_bytes} bytes) exceeds limit ({max_upload_bytes} bytes).",
                error_code="UPLOAD_TOO_LARGE",
            )

        staged_entries: list[tuple[str, str, Path, bytes]] = []

        for upload in uploads:
            clean_name = Path(upload.filename).name
            if not clean_name:
                raise UnsafeUploadError("Uploaded file is missing a valid filename.", error_code="INVALID_FILENAME")

            if clean_name.lower().endswith(".zip"):
                extracted = safe_extract_zip(
                    archive_bytes=upload.content,
                    target_dir=project_raw_dir,
                    allowed_extensions=allowed_extensions,
                    max_archive_bytes=max_upload_bytes,
                    max_files=max_archive_files,
                )
                for rec in extracted:
                    raw_bytes = rec.resolved_path.read_bytes()
                    staged_entries.append(
                        (rec.relative_path, Path(rec.relative_path).name, rec.resolved_path, raw_bytes)
                    )
            else:
                if len(upload.content) > max_upload_bytes:
                    raise UnsafeUploadError(
                        f"File '{clean_name}' exceeds maximum size of {max_upload_bytes} bytes.",
                        error_code="FILE_TOO_LARGE",
                    )
                rel = upload.filename.replace("\\", "/").lstrip("/")
                dest_path = resolve_within_root(project_raw_dir, rel)
                validate_file_extension(dest_path.name, allowed_extensions)
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                # Preserve original immutable bytes verbatim
                dest_path.write_bytes(upload.content)
                staged_entries.append((rel, clean_name, dest_path, upload.content))

        if len(staged_entries) > max_archive_files:
            raise UnsafeUploadError(
                f"Upload contains {len(staged_entries)} files, exceeding limit of {max_archive_files}.",
                error_code="TOO_MANY_FILES",
            )

        for rel_path, orig_name, resolved_path, raw_bytes in staged_entries:
            if rel_path in seen_paths:
                raise UnsafeUploadError(
                    f"Duplicate file path detected in upload: '{rel_path}'",
                    error_code="DUPLICATE_FILE_PATH",
                )
            seen_paths.add(rel_path)

            sha256 = hashlib.sha256(raw_bytes).hexdigest()
            dup_of = seen_hashes.get(sha256)
            is_dup = dup_of is not None
            if is_dup:
                duplicate_count += 1
            else:
                seen_hashes[sha256] = rel_path

            text, encoding = decode_source_bytes(raw_bytes)
            fmt_res: FormatDetectionResult = detect_cobol_format(text, requested_format)
            metrics = compute_line_metrics(text, fmt_res.source_format)
            classification, is_main, prog_hint = classify_cobol_source(rel_path, text)
            storage_relpath = str(resolved_path.relative_to(upload_root.resolve())).replace("\\", "/")

            ingested.append(
                IngestedFileMetadata(
                    relative_path=rel_path,
                    original_filename=orig_name,
                    storage_relpath=storage_relpath,
                    resolved_path=resolved_path,
                    classification=classification,
                    is_probable_main_program=is_main,
                    program_id_hint=prog_hint,
                    source_format=fmt_res.source_format,
                    format_detection_method=fmt_res.detection_method,
                    encoding=encoding,
                    size_bytes=len(raw_bytes),
                    sha256=sha256,
                    is_duplicate_content=is_dup,
                    duplicate_of_path=dup_of,
                    line_metrics=metrics,
                )
            )

        manifest_input = "|".join(f"{item.relative_path}:{item.sha256}" for item in sorted(ingested, key=lambda x: x.relative_path))
        manifest_sha256 = hashlib.sha256(manifest_input.encode("utf-8")).hexdigest()

        return IngestionBatchResult(
            files=ingested,
            manifest_sha256=manifest_sha256,
            duplicate_files_detected=duplicate_count,
            programs_count=sum(1 for f in ingested if f.classification == "PROGRAM"),
            copybooks_count=sum(1 for f in ingested if f.classification == "COPYBOOK"),
        )
