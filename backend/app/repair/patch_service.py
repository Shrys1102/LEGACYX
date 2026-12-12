"""Safe Patch Generation, Unified Diff Verification, Versioned Apply, and Rollback (M6 Phase 3)."""

from __future__ import annotations

import difflib
import hashlib
import shutil
from pathlib import Path

from fastapi import status
from pydantic import BaseModel, Field

from app.core.exceptions import LegacyXError
from app.core.security import resolve_within_root
from app.migration.java_generator import GeneratedFileRecord
from app.migration.validator import CodeValidationResult, GeneratedCodeValidator


class ProposedPatchBundle(BaseModel):
    """Immutable unified-diff proposal anchored to exact original file SHA-256."""

    target_relative_path: str
    original_sha256: str
    patched_sha256: str
    unified_diff: str
    patched_content: str
    static_validation: CodeValidationResult
    patch_applicable: bool
    detail: str


class SafePatchService:
    """Generates, validates, and applies version-isolated patches without mutating prior artifacts."""

    def build_patch_proposal(
        self,
        *,
        authorized_migration_dir: Path,
        target_relative_path: str,
        search_snippet: str | None = None,
        replace_snippet: str | None = None,
        explicit_patched_content: str | None = None,
        fallback_comment: str | None = None,
    ) -> ProposedPatchBundle:
        # Security boundary: block traversal or paths outside authorized generated migration dir
        if not target_relative_path.endswith(".java"):
            raise LegacyXError(
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="INVALID_PATCH_TARGET",
                title="Invalid Patch Target",
                detail="Self-healing patches may only target .java artifacts inside generated migration directories.",
            )

        target_path = resolve_within_root(authorized_migration_dir, target_relative_path)
        if not target_path.is_file():
            raise LegacyXError(
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="PATCH_TARGET_NOT_FOUND",
                title="Patch Target Not Found",
                detail=f"Target artifact '{target_relative_path}' does not exist in '{authorized_migration_dir}'.",
            )

        raw_bytes = target_path.read_bytes()
        orig_sha = hashlib.sha256(raw_bytes).hexdigest()
        original_text = raw_bytes.decode("utf-8", errors="replace").replace("\r\n", "\n")

        patched_text = original_text
        applicable = True
        detail = "Patch snippet matched cleanly and passed static Java validation."

        if explicit_patched_content is not None:
            patched_text = explicit_patched_content
        elif search_snippet and replace_snippet and search_snippet in original_text:
            patched_text = original_text.replace(search_snippet, replace_snippet, 1)
        elif replace_snippet and fallback_comment:
            # Explicit review annotation comment appended before class end when manual edit required
            patched_text = original_text
            applicable = False
            detail = "Target snippet could not be matched uniquely; human patch authoring required."
        else:
            applicable = False
            detail = "No deterministic replacement snippet matched target Java file; supply explicit patched content or refine snippet."

        patched_sha = hashlib.sha256(patched_text.encode("utf-8")).hexdigest()
        diff_lines = list(
            difflib.unified_diff(
                original_text.splitlines(keepends=True),
                patched_text.splitlines(keepends=True),
                fromfile=f"a/{target_relative_path}",
                tofile=f"b/{target_relative_path}",
            )
        )
        unified_diff = "".join(diff_lines)

        pom_path = authorized_migration_dir / "pom.xml"
        pom_content = (
            pom_path.read_text(encoding="utf-8", errors="replace")
            if pom_path.is_file()
            else '<project xmlns="http://maven.apache.org/POM/4.0.0"><modelVersion>4.0.0</modelVersion></project>'
        )
        static_res = GeneratedCodeValidator().validate(
            [
                GeneratedFileRecord(
                    relative_path="pom.xml",
                    artifact_type="POM",
                    sha256=hashlib.sha256(pom_content.encode("utf-8")).hexdigest(),
                    line_count=len(pom_content.splitlines()),
                    content=pom_content,
                ),
                GeneratedFileRecord(
                    relative_path=target_relative_path,
                    artifact_type="JAVA_SERVICE",
                    sha256=patched_sha,
                    line_count=len(patched_text.splitlines()),
                    content=patched_text,
                ),
            ]
        )
        if not static_res.is_valid:
            applicable = False
            errs = [d.message for d in static_res.diagnostics if d.severity == "ERROR"]
            detail = f"Proposed patch failed static code validation: {errs}"

        return ProposedPatchBundle(
            target_relative_path=target_relative_path,
            original_sha256=orig_sha,
            patched_sha256=patched_sha,
            unified_diff=unified_diff,
            patched_content=patched_text,
            static_validation=static_res,
            patch_applicable=applicable,
            detail=detail,
        )

    def apply_patch_to_new_version(
        self,
        *,
        source_migration_dir: Path,
        new_migration_dir: Path,
        target_relative_path: str,
        expected_original_sha256: str,
        patched_content: str,
    ) -> dict[str, GeneratedFileRecord]:
        """Verify hash integrity, copy migration bundle to v<N+1>, and apply validated Java patch."""
        src_target = resolve_within_root(source_migration_dir, target_relative_path)
        if not src_target.is_file():
            raise LegacyXError(
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="PATCH_TARGET_NOT_FOUND",
                title="Patch Source Missing",
                detail=f"Cannot locate '{target_relative_path}' in source migration directory.",
            )

        current_sha = hashlib.sha256(src_target.read_bytes()).hexdigest()
        if current_sha != expected_original_sha256:
            raise LegacyXError(
                status_code=status.HTTP_409_CONFLICT,
                error_code="ARTIFACT_HASH_MISMATCH",
                title="Artifact Hash Mismatch",
                detail=(
                    f"Original file '{target_relative_path}' changed on disk "
                    f"(expected {expected_original_sha256[:12]}..., found {current_sha[:12]}...)."
                ),
            )

        if new_migration_dir.exists():
            shutil.rmtree(new_migration_dir)
        shutil.copytree(source_migration_dir, new_migration_dir)

        dst_target = resolve_within_root(new_migration_dir, target_relative_path)
        dst_target.write_text(patched_content, encoding="utf-8")

        rebuilt: dict[str, GeneratedFileRecord] = {}
        for fpath in sorted(new_migration_dir.rglob("*")):
            if not fpath.is_file():
                continue
            rel = str(fpath.relative_to(new_migration_dir)).replace("\\", "/")
            if rel.startswith("legacyx/"):
                continue
            raw_bytes = fpath.read_bytes()
            text = raw_bytes.decode("utf-8", errors="replace")
            art_type = "POM" if rel == "pom.xml" else ("JAVA_TEST" if "/test/" in rel else "JAVA_SERVICE")
            if rel.endswith("CobolDecimal.java") or rel.endswith("CobolString.java"):
                art_type = "JAVA_RUNTIME"
            elif rel.endswith("State.java"):
                art_type = "JAVA_MODEL"
            elif rel.endswith("Main.java"):
                art_type = "JAVA_MAIN"

            rebuilt[rel] = GeneratedFileRecord(
                relative_path=rel,
                artifact_type=art_type,
                sha256=hashlib.sha256(raw_bytes).hexdigest(),
                line_count=len(text.splitlines()),
                content=text,
            )

        validation = GeneratedCodeValidator().validate(list(rebuilt.values()))
        if not validation.is_valid:
            shutil.rmtree(new_migration_dir, ignore_errors=True)
            errs = [d.message for d in validation.diagnostics if d.severity == "ERROR"]
            raise LegacyXError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="PATCH_VALIDATION_FAILED",
                title="Patched Project Failed Static Validation",
                detail=f"Static validation blocked patched project: {errs}",
            )
        return rebuilt
