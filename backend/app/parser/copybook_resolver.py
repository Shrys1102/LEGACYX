"""Deterministic COBOL COPYBOOK discovery, REPLACING expansion, and cycle/missing detection."""

from __future__ import annotations

import re
from pathlib import Path

from app.ingestion.format_detector import SourceFormat, detect_cobol_format
from app.parser.schemas import (
    CopybookReference,
    CopybookReplacingRule,
    CopybookResolutionReport,
    LineOrigin,
    ParserDiagnostic,
    PreprocessedUnit,
    SourceLocation,
)

# Matches COPY directives (limited to preprocessing metadata, never nested COBOL syntax)
_COPY_HEADER_RE = re.compile(
    r"^\s*COPY\s+([A-Z0-9_'\".-]+)(?:\s+(?:OF|IN)\s+([A-Z0-9_'\".-]+))?",
    re.IGNORECASE,
)
_REPLACING_PAIR_RE = re.compile(
    r"(?:==(.*?)==|(\S+))\s+BY\s+(?:==(.*?)==|(\S+?))(?=\s+==|\s+\.|\s*$|\s+BY\b|\s+[A-Z0-9_-])",
    re.IGNORECASE | re.DOTALL,
)


def _is_comment_line(line: str, source_format: SourceFormat) -> bool:
    if not line.strip():
        return False
    if source_format == SourceFormat.FIXED:
        if len(line) >= 7 and line[6] in ("*", "/"):
            return True
    return line.lstrip().startswith("*>")


def _strip_fixed_margins_for_directive(line: str, source_format: SourceFormat) -> str:
    if source_format == SourceFormat.FIXED:
        trimmed = line[:72] if len(line) > 72 else line
        return trimmed[7:] if len(trimmed) > 7 else ""
    return line


def _apply_replacing(text: str, rules: list[CopybookReplacingRule]) -> str:
    result = text
    for rule in rules:
        if rule.target:
            result = result.replace(rule.target, rule.replacement)
    return result


def _locate_copybook(
    copybook_name: str,
    referencing_file: str,
    files_by_relpath: dict[str, str],
    copybook_dirs: list[str],
) -> str | None:
    clean_name = copybook_name.strip().strip("'\"").rstrip(".")
    stem = Path(clean_name).stem.lower()
    lower_map = {rel.lower(): rel for rel in files_by_relpath}

    ref_parent = str(Path(referencing_file).parent).replace("\\", "/")
    search_prefixes: list[str] = []
    if ref_parent and ref_parent != ".":
        search_prefixes.append(ref_parent)
    for d in copybook_dirs:
        norm = d.strip("/").replace("\\", "/")
        if norm and norm not in search_prefixes:
            search_prefixes.append(norm)
    search_prefixes.append("")

    candidate_names = [clean_name]
    if "." not in Path(clean_name).name:
        candidate_names.extend([f"{clean_name}.cpy", f"{clean_name}.cbl", f"{clean_name}.cob"])

    for prefix in search_prefixes:
        for cand in candidate_names:
            rel_cand = f"{prefix}/{cand}".lstrip("/").lower()
            if rel_cand in lower_map:
                return lower_map[rel_cand]

    # Fallback: match by basename stem across project
    for rel in sorted(files_by_relpath):
        rel_path = Path(rel)
        if rel_path.stem.lower() == stem and rel_path.suffix.lower() in (".cpy", ".cbl", ".cob", ".cobol", ""):
            return rel
    return None


def resolve_and_expand_copybooks(
    *,
    entry_file: str,
    files_by_relpath: dict[str, str],
    source_format: SourceFormat,
    copybook_dirs: list[str] | None = None,
) -> PreprocessedUnit:
    """Resolve COPY directives recursively, preserving origin line mappings and diagnostics."""
    dirs = copybook_dirs or ["copybooks", "cpy", "include"]
    report = CopybookResolutionReport()
    expanded_lines: list[str] = []
    origin_by_line: dict[int, LineOrigin] = {}

    def _expand_file(
        current_file: str,
        text: str,
        fmt: SourceFormat,
        active_stack: list[str],
        replacing_rules: list[CopybookReplacingRule],
    ) -> None:
        raw_lines = text.splitlines()
        idx = 0
        while idx < len(raw_lines):
            line_no = idx + 1
            raw_line = raw_lines[idx]

            if _is_comment_line(raw_line, fmt):
                expanded_no = len(expanded_lines) + 1
                expanded_lines.append(raw_line)
                origin_by_line[expanded_no] = LineOrigin(current_file, line_no, raw_line)
                idx += 1
                continue

            code_part = _strip_fixed_margins_for_directive(raw_line, fmt)
            copy_match = _COPY_HEADER_RE.match(code_part)
            if not copy_match:
                out_line = _apply_replacing(raw_line, replacing_rules) if replacing_rules else raw_line
                expanded_no = len(expanded_lines) + 1
                expanded_lines.append(out_line)
                origin_by_line[expanded_no] = LineOrigin(current_file, line_no, raw_line)
                idx += 1
                continue

            # Collect full multi-line COPY statement until period terminator
            directive_parts = [code_part]
            end_idx = idx
            while "." not in directive_parts[-1] and (end_idx + 1) < len(raw_lines):
                end_idx += 1
                next_code = _strip_fixed_margins_for_directive(raw_lines[end_idx], fmt)
                directive_parts.append(next_code)
            full_directive = " ".join(part.strip() for part in directive_parts)

            cb_name = copy_match.group(1).strip().strip("'\"").rstrip(".")
            lib_name = copy_match.group(2).strip().strip("'\"").rstrip(".") if copy_match.group(2) else None

            local_rules: list[CopybookReplacingRule] = list(replacing_rules)
            repl_idx = full_directive.upper().find("REPLACING")
            if repl_idx != -1:
                repl_body = full_directive[repl_idx + len("REPLACING") :].rstrip(".")
                for pair in _REPLACING_PAIR_RE.finditer(repl_body):
                    target = (pair.group(1) if pair.group(1) is not None else pair.group(2)) or ""
                    repl = (pair.group(3) if pair.group(3) is not None else pair.group(4)) or ""
                    if target:
                        local_rules.append(CopybookReplacingRule(target=target, replacement=repl))

            resolved_path = _locate_copybook(cb_name, current_file, files_by_relpath, dirs)
            if resolved_path is None:
                report.references.append(
                    CopybookReference(
                        copybook_name=cb_name,
                        library_name=lib_name,
                        referenced_from_file=current_file,
                        referenced_at_line=line_no,
                        resolved_file=None,
                        status="MISSING",
                        replacing_rules=local_rules,
                    )
                )
                if cb_name not in report.missing_copybooks:
                    report.missing_copybooks.append(cb_name)
                report.diagnostics.append(
                    ParserDiagnostic(
                        severity="ERROR",
                        code="MISSING_COPYBOOK",
                        message=f"Referenced copybook '{cb_name}' could not be located in project files.",
                        location=SourceLocation(file=current_file, line=line_no, column=0),
                        offending_token=cb_name,
                        phase="COPYBOOK",
                    )
                )
                placeholder = f"      * MISSING COPYBOOK: {cb_name}"
                expanded_no = len(expanded_lines) + 1
                expanded_lines.append(placeholder)
                origin_by_line[expanded_no] = LineOrigin(current_file, line_no, raw_line)
                idx = end_idx + 1
                continue

            if resolved_path in active_stack:
                cycle = [*active_stack, resolved_path]
                report.references.append(
                    CopybookReference(
                        copybook_name=cb_name,
                        library_name=lib_name,
                        referenced_from_file=current_file,
                        referenced_at_line=line_no,
                        resolved_file=resolved_path,
                        status="CIRCULAR",
                        replacing_rules=local_rules,
                        cycle_path=cycle,
                    )
                )
                report.circular_chains.append(cycle)
                report.diagnostics.append(
                    ParserDiagnostic(
                        severity="ERROR",
                        code="CIRCULAR_COPYBOOK",
                        message=f"Circular copybook dependency detected: {' -> '.join(cycle)}",
                        location=SourceLocation(file=current_file, line=line_no, column=0),
                        offending_token=cb_name,
                        phase="COPYBOOK",
                    )
                )
                placeholder = f"      * CIRCULAR COPYBOOK BLOCKED: {cb_name}"
                expanded_no = len(expanded_lines) + 1
                expanded_lines.append(placeholder)
                origin_by_line[expanded_no] = LineOrigin(current_file, line_no, raw_line)
                idx = end_idx + 1
                continue

            report.references.append(
                CopybookReference(
                    copybook_name=cb_name,
                    library_name=lib_name,
                    referenced_from_file=current_file,
                    referenced_at_line=line_no,
                    resolved_file=resolved_path,
                    status="RESOLVED",
                    replacing_rules=local_rules,
                )
            )
            cb_text = files_by_relpath[resolved_path]
            cb_fmt = detect_cobol_format(cb_text, "auto").source_format
            _expand_file(resolved_path, cb_text, cb_fmt, [*active_stack, resolved_path], local_rules)
            idx = end_idx + 1

    entry_text = files_by_relpath[entry_file]
    _expand_file(entry_file, entry_text, source_format, [entry_file], [])

    return PreprocessedUnit(
        entry_file=entry_file,
        expanded_source="\n".join(expanded_lines) + "\n",
        origin_by_line=origin_by_line,
        copybook_report=report,
    )
