"""Security primitives for path containment and storage isolation."""

from __future__ import annotations

from pathlib import Path

from app.core.exceptions import UnsafeUploadError


def resolve_within_root(base_dir: Path, relative_path: str | Path) -> Path:
    """Resolve a relative path strictly inside base_dir, rejecting traversal or absolute paths."""
    candidate = Path(relative_path)
    if candidate.is_absolute():
        raise UnsafeUploadError(
            f"Absolute paths are forbidden in untrusted inputs: '{relative_path}'",
            error_code="PATH_TRAVERSAL_BLOCKED",
        )
    if any(part == ".." for part in candidate.parts):
        raise UnsafeUploadError(
            f"Parent directory traversal ('..') is forbidden: '{relative_path}'",
            error_code="PATH_TRAVERSAL_BLOCKED",
        )

    resolved_base = base_dir.resolve()
    resolved_target = (resolved_base / candidate).resolve()

    try:
        resolved_target.relative_to(resolved_base)
    except ValueError as exc:
        raise UnsafeUploadError(
            f"Resolved path escapes designated root boundary: '{relative_path}'",
            error_code="PATH_TRAVERSAL_BLOCKED",
        ) from exc

    return resolved_target


def validate_file_extension(filename: str, allowed_extensions: list[str]) -> str:
    """Validate that a filename carries an allowed extension and return normalized extension."""
    suffix = Path(filename).suffix.lower()
    if not suffix or suffix not in allowed_extensions:
        raise UnsafeUploadError(
            f"Unsupported or disallowed file extension '{suffix or '<none>'}' for '{filename}'.",
            error_code="DISALLOWED_FILE_EXTENSION",
        )
    return suffix
