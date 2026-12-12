"""Unit tests for untrusted upload archive extraction and path containment."""

from __future__ import annotations

import io
import stat
import zipfile
from pathlib import Path

import pytest

from app.core.exceptions import UnsafeUploadError
from app.ingestion.archive_guard import safe_extract_zip


def _build_zip(entries: list[tuple[str, bytes, int | None]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data, ext_attr in entries:
            info = zipfile.ZipInfo(name)
            if ext_attr is not None:
                info.external_attr = ext_attr
            zf.writestr(info, data)
    return buf.getvalue()


def test_safe_extract_zip_accepts_valid_cobol_archive(tmp_path: Path) -> None:
    archive = _build_zip([
        ("payroll/PAYCALC.cbl", b"       IDENTIFICATION DIVISION.\n", None),
        ("payroll/PAYREC.cpy", b"       01 PAY-REC PIC X(10).\n", None),
    ])
    records = safe_extract_zip(
        archive_bytes=archive,
        target_dir=tmp_path / "staging",
        allowed_extensions=[".cbl", ".cpy"],
        max_archive_bytes=1024 * 1024,
        max_files=20,
    )
    assert len(records) == 2
    assert records[0].relative_path == "payroll/PAYCALC.cbl"
    assert len(records[0].sha256) == 64
    assert records[0].resolved_path.exists()


def test_safe_extract_zip_blocks_path_traversal(tmp_path: Path) -> None:
    archive = _build_zip([("../../evil.cbl", b"DISPLAY 'PWNED'.", None)])
    with pytest.raises(UnsafeUploadError) as exc_info:
        safe_extract_zip(
            archive_bytes=archive,
            target_dir=tmp_path / "staging",
            allowed_extensions=[".cbl"],
            max_archive_bytes=1024 * 1024,
            max_files=20,
        )
    assert exc_info.value.error_code == "PATH_TRAVERSAL_BLOCKED"


def test_safe_extract_zip_blocks_disallowed_extensions(tmp_path: Path) -> None:
    archive = _build_zip([("payload.exe", b"MZ...", None)])
    with pytest.raises(UnsafeUploadError) as exc_info:
        safe_extract_zip(
            archive_bytes=archive,
            target_dir=tmp_path / "staging",
            allowed_extensions=[".cbl", ".cpy"],
            max_archive_bytes=1024 * 1024,
            max_files=20,
        )
    assert exc_info.value.error_code == "DISALLOWED_FILE_EXTENSION"


def test_safe_extract_zip_blocks_symlinks(tmp_path: Path) -> None:
    symlink_attr = (stat.S_IFLNK | 0o777) << 16
    archive = _build_zip([("link.cbl", b"/etc/passwd", symlink_attr)])
    with pytest.raises(UnsafeUploadError) as exc_info:
        safe_extract_zip(
            archive_bytes=archive,
            target_dir=tmp_path / "staging",
            allowed_extensions=[".cbl"],
            max_archive_bytes=1024 * 1024,
            max_files=20,
        )
    assert exc_info.value.error_code == "SYMLINK_FORBIDDEN"


def test_safe_extract_zip_blocks_oversized_archive(tmp_path: Path) -> None:
    archive = _build_zip([("BIG.cbl", b"A" * 2048, None)])
    with pytest.raises(UnsafeUploadError) as exc_info:
        safe_extract_zip(
            archive_bytes=archive,
            target_dir=tmp_path / "staging",
            allowed_extensions=[".cbl"],
            max_archive_bytes=512,
            max_files=20,
        )
    assert exc_info.value.error_code == "ARCHIVE_TOO_LARGE"
