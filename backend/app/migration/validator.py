"""Static validator for generated Java 21 sources and Maven manifests."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from pydantic import BaseModel, Field

from app.migration.java_generator import GeneratedFileRecord

_FORBIDDEN_APIS = (
    ("Runtime.getRuntime", "FORBIDDEN_RUNTIME_EXEC"),
    ("ProcessBuilder", "FORBIDDEN_PROCESS_BUILDER"),
    ("java.net.Socket", "FORBIDDEN_RAW_SOCKET"),
    ("ServerSocket", "FORBIDDEN_RAW_SOCKET"),
    ("javax.script.ScriptEngine", "FORBIDDEN_SCRIPT_ENGINE"),
    ("Class.forName", "FORBIDDEN_DYNAMIC_CLASSLOAD"),
    ("Files.delete", "FORBIDDEN_FILE_DELETE"),
)

_FLOAT_DOUBLE_RE = re.compile(r"\b(?:float|double)\s+[A-Za-z_][A-Za-z0-9_]*")
_PACKAGE_RE = re.compile(r"^\s*package\s+[a-z0-9_.]+\s*;", re.MULTILINE)
_CLASS_RE = re.compile(r"\b(?:public\s+)?(?:final\s+)?(?:class|record|interface|enum)\s+[A-Za-z_][A-Za-z0-9_]*")


class CodeValidationDiagnostic(BaseModel):
    severity: str  # ERROR | WARNING
    code: str
    file: str
    line: int | None = None
    message: str


class CodeValidationResult(BaseModel):
    is_valid: bool
    checks_run: list[str] = Field(default_factory=list)
    diagnostics: list[CodeValidationDiagnostic] = Field(default_factory=list)


def _check_balanced_delimiters(java_code: str) -> tuple[bool, str | None]:
    brace_depth = 0
    paren_depth = 0
    in_string = False
    in_char = False
    in_line_comment = False
    in_block_comment = False
    i = 0
    line_no = 1
    n = len(java_code)

    while i < n:
        ch = java_code[i]
        nxt = java_code[i + 1] if i + 1 < n else ""

        if ch == "\n":
            line_no += 1
            in_line_comment = False
            i += 1
            continue
        if in_line_comment:
            i += 1
            continue
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue
        if in_string:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if in_char:
            if ch == "\\":
                i += 2
                continue
            if ch == "'":
                in_char = False
            i += 1
            continue

        if ch == "/" and nxt == "/":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch == '"':
            in_string = True
            i += 1
            continue
        if ch == "'":
            in_char = True
            i += 1
            continue

        if ch == "{":
            brace_depth += 1
        elif ch == "}":
            brace_depth -= 1
            if brace_depth < 0:
                return False, f"Unmatched closing brace '}}' at line {line_no}"
        elif ch == "(":
            paren_depth += 1
        elif ch == ")":
            paren_depth -= 1
            if paren_depth < 0:
                return False, f"Unmatched closing parenthesis ')' at line {line_no}"
        i += 1

    if brace_depth != 0:
        return False, f"Unbalanced braces (remaining depth={brace_depth})"
    if paren_depth != 0:
        return False, f"Unbalanced parentheses (remaining depth={paren_depth})"
    return True, None


class GeneratedCodeValidator:
    """Runs deterministic syntax, safety, and numeric-type checks on generated files."""

    def validate(self, files: list[GeneratedFileRecord]) -> CodeValidationResult:
        diagnostics: list[CodeValidationDiagnostic] = []
        checks = [
            "maven_pom_xml_well_formed",
            "java_package_and_class_structure",
            "java_delimiter_balance",
            "forbidden_unsafe_apis",
            "no_float_double_financial_drift",
        ]

        pom_files = [f for f in files if f.relative_path == "pom.xml"]
        if not pom_files:
            diagnostics.append(
                CodeValidationDiagnostic(
                    severity="ERROR",
                    code="MISSING_POM_XML",
                    file="pom.xml",
                    message="Generated Maven project is missing pom.xml.",
                )
            )
        else:
            try:
                ET.fromstring(pom_files[0].content)
            except ET.ParseError as exc:
                diagnostics.append(
                    CodeValidationDiagnostic(
                        severity="ERROR",
                        code="INVALID_POM_XML",
                        file="pom.xml",
                        message=f"pom.xml failed XML parsing: {exc}",
                    )
                )

        for rec in files:
            if not rec.relative_path.endswith(".java"):
                continue

            if not _PACKAGE_RE.search(rec.content):
                diagnostics.append(
                    CodeValidationDiagnostic(
                        severity="ERROR",
                        code="MISSING_PACKAGE_DECL",
                        file=rec.relative_path,
                        line=1,
                        message="Java file is missing a package declaration.",
                    )
                )
            if not _CLASS_RE.search(rec.content):
                diagnostics.append(
                    CodeValidationDiagnostic(
                        severity="ERROR",
                        code="MISSING_TYPE_DECL",
                        file=rec.relative_path,
                        line=1,
                        message="Java file does not declare a class/record/interface.",
                    )
                )

            ok, err_msg = _check_balanced_delimiters(rec.content)
            if not ok and err_msg:
                diagnostics.append(
                    CodeValidationDiagnostic(
                        severity="ERROR",
                        code="UNBALANCED_SYNTAX",
                        file=rec.relative_path,
                        message=err_msg,
                    )
                )

            for idx, line in enumerate(rec.content.splitlines(), start=1):
                for pattern, code in _FORBIDDEN_APIS:
                    if pattern in line:
                        diagnostics.append(
                            CodeValidationDiagnostic(
                                severity="ERROR",
                                code=code,
                                file=rec.relative_path,
                                line=idx,
                                message=f"Forbidden unsafe API '{pattern}' detected.",
                            )
                        )
                if _FLOAT_DOUBLE_RE.search(line):
                    diagnostics.append(
                        CodeValidationDiagnostic(
                            severity="ERROR",
                            code="FLOATING_POINT_PROHIBITED",
                            file=rec.relative_path,
                            line=idx,
                            message="Floating-point float/double types are prohibited; use BigDecimal or integer types.",
                        )
                    )
                if "LEGACYX_UNSUPPORTED_CONDITION" in line or "LEGACYX_REVIEW_REQUIRED" in line:
                    diagnostics.append(
                        CodeValidationDiagnostic(
                            severity="WARNING",
                            code="UNSUPPORTED_CONDITION_REVIEW_REQUIRED",
                            file=rec.relative_path,
                            line=idx,
                            message="Generated code contains unsupported construct or condition stub marked for mandatory human review.",
                        )
                    )

        has_errors = any(d.severity == "ERROR" for d in diagnostics)
        return CodeValidationResult(
            is_valid=not has_errors,
            checks_run=checks,
            diagnostics=diagnostics,
        )
