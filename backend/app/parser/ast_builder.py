"""Deterministic ANTLR4 AST-to-Canonical-IR visitor over cobol-py parse trees."""

from __future__ import annotations

import re
from typing import Any

from antlr4 import CommonTokenStream
from antlr4.ParserRuleContext import ParserRuleContext
from cobol_py import CobolParser, CobolVisitor

from app.analyzer.ir_schemas import (
    BranchIR,
    Condition88IR,
    DataItemIR,
    DataTypeCategory,
    DivisionSummaryIR,
    ExpressionIR,
    FileDescriptorIR,
    ParagraphIR,
    ProgramIR,
    ProgramMetadataIR,
    SectionIR,
    SourceSpan,
    StatementIR,
    SupportClassification,
)
from app.analyzer.pic_parser import analyze_pic_clause
from app.parser.schemas import LineOrigin, ParserDiagnostic, SourceLocation

_IDENT_RE = re.compile(r"[A-Z][A-Z0-9-]*", re.IGNORECASE)
_LIT_RE = re.compile(r"'(?:[^']*)'|\"(?:[^\"]*)\"|[+-]?\d+(?:\.\d+)?")
_OP_RE = re.compile(r">=|<=|<>|!=|=|>|<|\*\*|[+\-*/()]|\b(?:AND|OR|NOT|IS|EQUAL|GREATER|LESS|THAN)\b", re.IGNORECASE)

_COBOL_KEYWORDS = {
    "AND", "OR", "NOT", "IS", "EQUAL", "TO", "GREATER", "LESS", "THAN", "ZERO", "ZEROS",
    "ZEROES", "SPACE", "SPACES", "LOW-VALUE", "LOW-VALUES", "HIGH-VALUE", "HIGH-VALUES",
    "QUOTE", "QUOTES", "ALL", "TRUE", "FALSE", "NUMERIC", "ALPHABETIC", "POSITIVE", "NEGATIVE",
    "OF", "IN", "BY", "FROM", "GIVING", "INTO", "ROUNDED", "ON", "SIZE", "ERROR", "AT", "END",
    "WITH", "TEST", "BEFORE", "AFTER", "VARYING", "UNTIL", "TIMES", "THRU", "THROUGH",
}


class CobolIRBuilder(CobolVisitor):
    """Walks a CobolParser StartRuleContext AST and builds a parser-independent ProgramIR."""

    def __init__(
        self,
        *,
        tokens: CommonTokenStream,
        entry_filename: str,
        source_format: str,
        parser_name: str,
        parser_version: str,
        source_sha256: str,
        pp_to_origin: dict[int, LineOrigin],
    ) -> None:
        self.tokens = tokens
        self.entry_filename = entry_filename
        self.source_format = source_format
        self.parser_name = parser_name
        self.parser_version = parser_version
        self.source_sha256 = source_sha256
        self.pp_to_origin = pp_to_origin

        self.program_id = "UNKNOWN"
        self.divisions: dict[str, DivisionSummaryIR] = {
            "IDENTIFICATION": DivisionSummaryIR(name="IDENTIFICATION", present=False),
            "ENVIRONMENT": DivisionSummaryIR(name="ENVIRONMENT", present=False),
            "DATA": DivisionSummaryIR(name="DATA", present=False),
            "PROCEDURE": DivisionSummaryIR(name="PROCEDURE", present=False),
        }
        self.files: dict[str, FileDescriptorIR] = {}
        self.data_items: list[DataItemIR] = []
        self.sections: list[SectionIR] = []
        self.paragraphs: list[ParagraphIR] = []
        self.diagnostics: list[ParserDiagnostic] = []

        self._current_section: str | None = None
        self._current_data_section: str = "WORKING-STORAGE"
        self._level_stack: list[tuple[int, str]] = []
        self._data_counter = 0
        self._stmt_counter = 0
        self._para_counter = 0
        self._sec_counter = 0

    def build(self, tree: ParserRuleContext) -> tuple[ProgramIR, list[ParserDiagnostic]]:
        self.visit(tree)
        ir = ProgramIR(
            metadata=ProgramMetadataIR(
                program_id=self.program_id,
                source_filename=self.entry_filename,
                source_format=self.source_format,
                parser_name=self.parser_name,
                parser_version=self.parser_version,
                source_sha256=self.source_sha256,
            ),
            divisions=self.divisions,
            files=list(self.files.values()),
            data_items=self.data_items,
            sections=self.sections,
            paragraphs=self.paragraphs,
        )
        return ir, self.diagnostics

    # --- Helpers ------------------------------------------------------------

    def _ctx_text(self, ctx: ParserRuleContext | None) -> str:
        if ctx is None or ctx.start is None or ctx.stop is None:
            return ""
        text = self.tokens.getText(ctx.start, ctx.stop)
        return " ".join(text.split())

    def _ctx_span(self, ctx: ParserRuleContext | None) -> SourceSpan:
        if ctx is None or ctx.start is None:
            return SourceSpan(file=self.entry_filename, start_line=1, end_line=1)
        pp_start = max(1, ctx.start.line)
        pp_end = max(pp_start, ctx.stop.line if ctx.stop else pp_start)
        orig_start = self.pp_to_origin.get(pp_start)
        orig_end = self.pp_to_origin.get(pp_end)

        file_name = orig_start.file if orig_start else self.entry_filename
        start_line = orig_start.line if orig_start else pp_start
        end_line = orig_end.line if (orig_end and orig_end.file == file_name) else start_line

        return SourceSpan(
            file=file_name,
            start_line=start_line,
            end_line=max(start_line, end_line),
            start_column=ctx.start.column,
            end_column=ctx.stop.column if ctx.stop else None,
            source_text=self._ctx_text(ctx)[:240] or None,
        )

    def _collect_ast_identifiers(self, ctx: ParserRuleContext | None) -> list[str]:
        """Traverse ANTLR4 subtree collecting genuine Identifier/DataName/ConditionName nodes."""
        if ctx is None:
            return []
        idents: list[str] = []
        seen: set[str] = set()

        def _walk(node: Any) -> None:
            if isinstance(node, (CobolParser.IdentifierContext, CobolParser.QualifiedDataNameContext)):
                name = self._base_identifier_name(node)
                if name and name not in _COBOL_KEYWORDS and name not in seen:
                    seen.add(name)
                    idents.append(name)
                return
            if isinstance(node, CobolParser.ConditionNameReferenceContext):
                name = self._base_identifier_name(node)
                if name and name not in _COBOL_KEYWORDS and name not in seen:
                    seen.add(name)
                    idents.append(name)
                return
            if hasattr(node, "children") and node.children:
                for ch in node.children:
                    # Do not descend into nested statements when collecting outer clause identifiers
                    if isinstance(ch, CobolParser.StatementContext) and ch is not ctx:
                        continue
                    _walk(ch)

        _walk(ctx)
        return idents

    def _extract_identifiers(self, ctx: ParserRuleContext | None) -> list[str]:
        return self._collect_ast_identifiers(ctx)

    def _base_identifier_name(self, ctx: ParserRuleContext | None) -> str:
        raw = self._ctx_text(ctx).upper()
        if not raw:
            return ""
        head = raw.split("(", 1)[0].strip()
        return head.split()[0] if head else ""

    def _build_expression(self, ctx: ParserRuleContext | None) -> ExpressionIR | None:
        if ctx is None:
            return None
        raw = self._ctx_text(ctx)
        if not raw:
            return None
        unique_idents = self._collect_ast_identifiers(ctx)
        literals = _LIT_RE.findall(raw)
        operators = [m.upper() for m in _OP_RE.findall(raw)]
        return ExpressionIR(
            raw_text=raw,
            identifiers=unique_idents,
            literals=literals,
            operators=operators,
        )

    # --- Divisions ----------------------------------------------------------

    def visitIdentificationDivision(self, ctx: CobolParser.IdentificationDivisionContext):
        self.divisions["IDENTIFICATION"] = DivisionSummaryIR(
            name="IDENTIFICATION", present=True, source_span=self._ctx_span(ctx)
        )
        return self.visitChildren(ctx)

    def visitProgramIdParagraph(self, ctx: CobolParser.ProgramIdParagraphContext):
        if ctx.programName() is not None:
            self.program_id = self._ctx_text(ctx.programName()).strip(".'\"").upper()
        return self.visitChildren(ctx)

    def visitEnvironmentDivision(self, ctx: CobolParser.EnvironmentDivisionContext):
        self.divisions["ENVIRONMENT"] = DivisionSummaryIR(
            name="ENVIRONMENT", present=True, source_span=self._ctx_span(ctx)
        )
        return self.visitChildren(ctx)

    def visitFileControlEntry(self, ctx: CobolParser.FileControlEntryContext):
        sel = ctx.selectClause()
        if sel is not None and sel.fileName() is not None:
            fname = self._ctx_text(sel.fileName()).upper()
            assign_to = None
            org = None
            access = None
            status_var = None
            for clause in ctx.fileControlClause():
                txt = self._ctx_text(clause).upper()
                if txt.startswith("ASSIGN"):
                    assign_to = txt.replace("ASSIGN TO", "").replace("ASSIGN", "").strip()
                elif "ORGANIZATION" in txt:
                    org = txt.split()[-1]
                elif "ACCESS" in txt:
                    access = txt.split()[-1]
                elif "FILE STATUS" in txt:
                    status_var = txt.split()[-1]
            self.files[fname] = FileDescriptorIR(
                logical_name=fname,
                assign_to=assign_to,
                organization=org,
                access_mode=access,
                file_status_var=status_var,
                source_span=self._ctx_span(ctx),
            )
        return self.visitChildren(ctx)

    def visitDataDivision(self, ctx: CobolParser.DataDivisionContext):
        self.divisions["DATA"] = DivisionSummaryIR(
            name="DATA", present=True, source_span=self._ctx_span(ctx)
        )
        return self.visitChildren(ctx)

    def visitFileSection(self, ctx: CobolParser.FileSectionContext):
        self._current_data_section = "FILE"
        self._level_stack.clear()
        return self.visitChildren(ctx)

    def visitFileDescriptionEntry(self, ctx: CobolParser.FileDescriptionEntryContext):
        if ctx.fileName() is not None:
            fname = self._ctx_text(ctx.fileName()).upper()
            if fname not in self.files:
                self.files[fname] = FileDescriptorIR(
                    logical_name=fname, source_span=self._ctx_span(ctx)
                )
            for desc in ctx.dataDescriptionEntry():
                fmt1 = desc.dataDescriptionEntryFormat1()
                if fmt1 is not None and fmt1.dataName() is not None:
                    rec_name = self._ctx_text(fmt1.dataName()).upper()
                    if rec_name not in self.files[fname].record_names:
                        self.files[fname].record_names.append(rec_name)
        return self.visitChildren(ctx)

    def visitWorkingStorageSection(self, ctx: CobolParser.WorkingStorageSectionContext):
        self._current_data_section = "WORKING-STORAGE"
        self._level_stack.clear()
        return self.visitChildren(ctx)

    def visitLocalStorageSection(self, ctx: CobolParser.LocalStorageSectionContext):
        self._current_data_section = "LOCAL-STORAGE"
        self._level_stack.clear()
        return self.visitChildren(ctx)

    def visitLinkageSection(self, ctx: CobolParser.LinkageSectionContext):
        self._current_data_section = "LINKAGE"
        self._level_stack.clear()
        return self.visitChildren(ctx)

    def visitDataDescriptionEntryFormat1(self, ctx: CobolParser.DataDescriptionEntryFormat1Context):
        if ctx.LEVEL_NUMBER_77() is not None:
            level = 77
        elif ctx.INTEGERLITERAL() is not None:
            level = int(ctx.INTEGERLITERAL().getText())
        else:
            level = 1

        if ctx.dataName() is not None:
            name = self._ctx_text(ctx.dataName()).upper()
        elif ctx.FILLER() is not None:
            name = "FILLER"
        else:
            name = f"UNNAMED_{self._data_counter + 1}"

        while self._level_stack and self._level_stack[-1][0] >= level:
            self._level_stack.pop()
        parent_name = self._level_stack[-1][1] if (self._level_stack and level not in (1, 77)) else None

        pic_raw: str | None = None
        if ctx.dataPictureClause():
            pic_ctx = ctx.dataPictureClause()[0]
            if pic_ctx.pictureString() is not None:
                pic_raw = self._ctx_text(pic_ctx.pictureString()).replace(" ", "")

        usage = "DISPLAY"
        if ctx.dataUsageClause():
            usage_txt = self._ctx_text(ctx.dataUsageClause()[0]).upper()
            for candidate in ("COMP-5", "COMP-4", "COMP-3", "COMP-2", "COMP-1", "COMP", "BINARY", "PACKED-DECIMAL", "INDEX", "POINTER", "DISPLAY"):
                if candidate in usage_txt:
                    usage = candidate
                    break

        value_clause = self._ctx_text(ctx.dataValueClause()[0]) if ctx.dataValueClause() else None

        occurs_min = None
        occurs_max = None
        occurs_dep = None
        if ctx.dataOccursClause():
            occ = ctx.dataOccursClause()[0]
            occ_txt = self._ctx_text(occ).upper()
            nums = re.findall(r"\b(\d+)\b", occ_txt)
            if occ.dataOccursTo() is not None and len(nums) >= 2:
                occurs_min = int(nums[0])
                occurs_max = int(nums[1])
            elif nums:
                occurs_min = int(nums[0])
                occurs_max = int(nums[0])
            if occ.dataOccursDepending() is not None:
                occurs_dep = self._ctx_text(occ.dataOccursDepending()).split()[-1].upper()

        redefines = None
        if ctx.dataRedefinesClause():
            red_txt = self._ctx_text(ctx.dataRedefinesClause()[0]).upper()
            redefines = red_txt.replace("REDEFINES", "").strip()

        is_group = pic_raw is None and usage not in ("INDEX", "POINTER")
        pic_info = analyze_pic_clause(pic_raw, usage=usage, is_group=is_group)

        self._data_counter += 1
        item = DataItemIR(
            id=f"DATA-{self._data_counter:04d}",
            name=name,
            level=level,
            section=self._current_data_section,
            parent_name=parent_name,
            is_group=is_group,
            pic_raw=pic_raw,
            canonical_type=pic_info.canonical_type,
            digits=pic_info.digits,
            scale=pic_info.scale,
            length=pic_info.length,
            signed=pic_info.signed,
            usage=usage,
            value_clause=value_clause,
            occurs_min=occurs_min,
            occurs_max=occurs_max,
            occurs_depending_on=occurs_dep,
            redefines=redefines,
            source_span=self._ctx_span(ctx),
        )
        self.data_items.append(item)
        if level != 77:
            self._level_stack.append((level, name))

        # Register INDEXED BY names from OCCURS clauses as INDEX data items
        if ctx.dataOccursClause():
            occ = ctx.dataOccursClause()[0]
            for idx_clause in self._as_list(occ.dataOccursIndexed()):
                for idx_name_ctx in self._as_list(idx_clause.indexName()):
                    idx_name = self._ctx_text(idx_name_ctx).upper()
                    if idx_name:
                        self._data_counter += 1
                        self.data_items.append(
                            DataItemIR(
                                id=f"DATA-{self._data_counter:04d}",
                                name=idx_name,
                                level=77,
                                section=self._current_data_section,
                                parent_name=name,
                                is_group=False,
                                canonical_type=DataTypeCategory.INDEX,
                                usage="INDEX",
                                source_span=self._ctx_span(idx_name_ctx),
                            )
                        )
        return None

    def visitDataDescriptionEntryFormat2(self, ctx: CobolParser.DataDescriptionEntryFormat2Context):
        # Level 66 RENAMES
        name = self._ctx_text(ctx.dataName()).upper() if ctx.dataName() else f"RENAMES_{self._data_counter + 1}"
        ren_txt = self._ctx_text(ctx.dataRenamesClause()).upper() if ctx.dataRenamesClause() else ""
        parts = ren_txt.replace("RENAMES", "").strip().split()
        target = parts[0] if parts else None
        thru = parts[-1] if ("THROUGH" in parts or "THRU" in parts) and len(parts) >= 3 else None

        self._data_counter += 1
        self.data_items.append(
            DataItemIR(
                id=f"DATA-{self._data_counter:04d}",
                name=name,
                level=66,
                section=self._current_data_section,
                is_group=False,
                canonical_type=DataTypeCategory.UNKNOWN,
                renames_target=target,
                renames_thru=thru,
                source_span=self._ctx_span(ctx),
            )
        )
        return None

    def visitDataDescriptionEntryFormat3(self, ctx: CobolParser.DataDescriptionEntryFormat3Context):
        # Level 88 Condition Name
        cond_name = self._ctx_text(ctx.conditionName()).upper() if ctx.conditionName() else "COND_88"
        val_txt = self._ctx_text(ctx.dataValueClause()) if ctx.dataValueClause() else ""
        vals = re.findall(r"'(?:[^']*)'|\"(?:[^\"]*)\"|[A-Z0-9.+-]+", val_txt)
        clean_vals = [v for v in vals if v.upper() not in ("VALUE", "VALUES", "IS", "ARE", "THRU", "THROUGH")]
        span = self._ctx_span(ctx)
        # Attach to most recent non-88 data item
        for item in reversed(self.data_items):
            if item.level != 88:
                item.conditions_88.append(Condition88IR(name=cond_name, values=clean_vals, source_span=span))
                break
        return None

    # --- Procedure Division -------------------------------------------------

    def visitProcedureDivision(self, ctx: CobolParser.ProcedureDivisionContext):
        self.divisions["PROCEDURE"] = DivisionSummaryIR(
            name="PROCEDURE", present=True, source_span=self._ctx_span(ctx)
        )
        return self.visitChildren(ctx)

    def visitProcedureSection(self, ctx: CobolParser.ProcedureSectionContext):
        header = ctx.procedureSectionHeader()
        sec_name = self._ctx_text(header.sectionName()).upper() if (header and header.sectionName()) else "UNNAMED-SECTION"
        self._sec_counter += 1
        sec = SectionIR(
            id=f"SEC-{self._sec_counter:03d}",
            name=sec_name,
            paragraphs=[],
            source_span=self._ctx_span(ctx),
        )
        self.sections.append(sec)
        prev = self._current_section
        self._current_section = sec_name
        self.visitChildren(ctx)
        self._current_section = prev
        return None

    def visitParagraphs(self, ctx: CobolParser.ParagraphsContext):
        # Capture any top-level sentences before the first named paragraph
        top_sentences = ctx.sentence()
        if top_sentences:
            stmts: list[StatementIR] = []
            for sent in top_sentences:
                for st in sent.statement():
                    parsed = self._parse_statement(st)
                    if parsed is not None:
                        stmts.append(parsed)
            if stmts:
                self._para_counter += 1
                self.paragraphs.append(
                    self._finalize_paragraph(
                        f"PARA-{self._para_counter:04d}",
                        "PROCEDURE-MAIN",
                        stmts,
                        self._ctx_span(ctx),
                    )
                )
        for para_ctx in ctx.paragraph():
            self.visitParagraph(para_ctx)
        return None

    def visitParagraph(self, ctx: CobolParser.ParagraphContext):
        para_name = self._ctx_text(ctx.paragraphName()).upper() if ctx.paragraphName() else "UNNAMED-PARA"
        stmts: list[StatementIR] = []
        for sent in ctx.sentence():
            for st in sent.statement():
                parsed = self._parse_statement(st)
                if parsed is not None:
                    stmts.append(parsed)

        self._para_counter += 1
        para_ir = self._finalize_paragraph(
            f"PARA-{self._para_counter:04d}",
            para_name,
            stmts,
            self._ctx_span(ctx),
        )
        self.paragraphs.append(para_ir)
        if self._current_section and self.sections:
            for sec in reversed(self.sections):
                if sec.name == self._current_section:
                    sec.paragraphs.append(para_name)
                    break
        return None

    def _finalize_paragraph(
        self,
        pid: str,
        name: str,
        stmts: list[StatementIR],
        span: SourceSpan,
    ) -> ParagraphIR:
        performs: list[str] = []
        reads: list[str] = []
        writes: list[str] = []

        def _collect(stmt: StatementIR) -> None:
            for p in stmt.perform_targets:
                if p not in performs:
                    performs.append(p)
            for r in stmt.reads:
                if r not in reads:
                    reads.append(r)
            for w in stmt.targets:
                if w not in writes:
                    writes.append(w)
            for child in stmt.children:
                _collect(child)

        for s in stmts:
            _collect(s)

        return ParagraphIR(
            id=pid,
            name=name,
            section_name=self._current_section,
            statements=stmts,
            performs=performs,
            reads=reads,
            writes=writes,
            source_span=span,
        )

    def _next_stmt_id(self) -> str:
        self._stmt_counter += 1
        return f"STMT-{self._stmt_counter:05d}"

    @staticmethod
    def _as_list(value: Any) -> list[Any]:
        if value is None:
            return []
        if isinstance(value, list):
            return value
        return [value]

    def _parse_statement_list(self, stmt_ctxs: Any) -> list[StatementIR]:
        out: list[StatementIR] = []
        for st in self._as_list(stmt_ctxs):
            parsed = self._parse_statement(st)
            if parsed is not None:
                out.append(parsed)
        return out

    def _extract_arithmetic_spec(self, verb: str, node: Any) -> dict[str, Any]:
        """Extract exact ANTLR4 operand groups for ADD/SUBTRACT/MULTIPLY/DIVIDE."""
        if verb == "ADD":
            if node.addToStatement() is not None:
                st = node.addToStatement()
                return {
                    "form": "TO",
                    "from": [self._ctx_text(x) for x in self._as_list(st.addFrom())],
                    "to": [self._ctx_text(x).replace("ROUNDED", "").strip() for x in self._as_list(st.addTo())],
                }
            if node.addToGivingStatement() is not None:
                st = node.addToGivingStatement()
                return {
                    "form": "GIVING",
                    "from": [self._ctx_text(x) for x in self._as_list(st.addFrom())],
                    "to": [self._ctx_text(x) for x in self._as_list(st.addToGiving())],
                    "giving": [self._ctx_text(x).replace("ROUNDED", "").strip() for x in self._as_list(st.addGiving())],
                }
        if verb == "SUBTRACT":
            if node.subtractFromStatement() is not None:
                st = node.subtractFromStatement()
                return {
                    "form": "FROM",
                    "subtrahends": [self._ctx_text(x) for x in self._as_list(st.subtractSubtrahend())],
                    "minuends": [self._ctx_text(x).replace("ROUNDED", "").strip() for x in self._as_list(st.subtractMinuend())],
                }
            if node.subtractFromGivingStatement() is not None:
                st = node.subtractFromGivingStatement()
                return {
                    "form": "GIVING",
                    "subtrahends": [self._ctx_text(x) for x in self._as_list(st.subtractSubtrahend())],
                    "minuend": self._ctx_text(st.subtractMinuendGiving()),
                    "giving": [self._ctx_text(x).replace("ROUNDED", "").strip() for x in self._as_list(st.subtractGiving())],
                }
        if verb == "MULTIPLY":
            if node.multiplyRegular() is not None:
                st = node.multiplyRegular()
                lhs = self._ctx_text(node.identifier() or node.literal())
                return {
                    "form": "IN_PLACE",
                    "lhs": lhs,
                    "operands": [self._ctx_text(x).replace("ROUNDED", "").strip() for x in self._as_list(st.multiplyRegularOperand())],
                }
            if node.multiplyGiving() is not None:
                st = node.multiplyGiving()
                lhs = self._ctx_text(node.identifier() or node.literal())
                rhs = self._ctx_text(st.multiplyGivingOperand())
                return {
                    "form": "GIVING",
                    "lhs": lhs,
                    "rhs": rhs,
                    "giving": [self._ctx_text(x).replace("ROUNDED", "").strip() for x in self._as_list(st.multiplyGivingResult())],
                }
        if verb == "DIVIDE":
            rem = self._ctx_text(node.divideRemainder().identifier()) if node.divideRemainder() is not None else None
            lhs = self._ctx_text(node.identifier() or node.literal())
            if node.divideIntoStatement() is not None:
                return {
                    "form": "INTO",
                    "divisor": lhs,
                    "targets": [self._ctx_text(x.identifier()) for x in self._as_list(node.divideIntoStatement().divideInto())],
                    "remainder": rem,
                }
            if node.divideIntoGivingStatement() is not None:
                st = node.divideIntoGivingStatement()
                giving_nodes = self._as_list(st.divideGivingPhrase().divideGiving()) if st.divideGivingPhrase() is not None else []
                return {
                    "form": "INTO_GIVING",
                    "divisor": lhs,
                    "dividend": self._ctx_text(st.identifier() or st.literal()),
                    "giving": [self._ctx_text(x.identifier()) for x in giving_nodes],
                    "remainder": rem,
                }
            if node.divideByGivingStatement() is not None:
                st = node.divideByGivingStatement()
                giving_nodes = self._as_list(st.divideGivingPhrase().divideGiving()) if st.divideGivingPhrase() is not None else []
                return {
                    "form": "BY_GIVING",
                    "dividend": lhs,
                    "divisor": self._ctx_text(st.identifier() or st.literal()),
                    "giving": [self._ctx_text(x.identifier()) for x in giving_nodes],
                    "remainder": rem,
                }
        return {"form": "RAW"}

    def _extract_perform_type_spec(self, perform_type_ctx: Any, mode: str) -> dict[str, Any]:
        spec: dict[str, Any] = {"mode": mode, "spec": self._ctx_text(perform_type_ctx)}
        if perform_type_ctx.performTimes() is not None:
            pt = perform_type_ctx.performTimes()
            spec["loop_kind"] = "TIMES"
            spec["count"] = self._ctx_text(pt.identifier() or pt.integerLiteral())
        elif perform_type_ctx.performUntil() is not None:
            pu = perform_type_ctx.performUntil()
            spec["loop_kind"] = "UNTIL"
            spec["until"] = self._ctx_text(pu.condition())
            spec["test_after"] = pu.performTestClause() is not None and "AFTER" in self._ctx_text(pu.performTestClause()).upper()
        elif perform_type_ctx.performVarying() is not None:
            pv = perform_type_ctx.performVarying()
            clauses = self._as_list(pv.performVaryingClause())
            if clauses:
                phrase = clauses[0].performVaryingPhrase() if clauses[0].performVaryingPhrase() is not None else None
                if phrase is not None:
                    spec["loop_kind"] = "VARYING"
                    spec["var"] = self._ctx_text(phrase.identifier() or phrase.literal())
                    pf = phrase.performFrom()
                    pb = phrase.performBy()
                    pu = phrase.performUntil()
                    spec["from"] = (
                        self._ctx_text(pf.identifier() or pf.literal() or pf.arithmeticExpression())
                        if pf is not None
                        else "1"
                    )
                    spec["by"] = (
                        self._ctx_text(pb.identifier() or pb.literal() or pb.arithmeticExpression())
                        if pb is not None
                        else "1"
                    )
                    spec["until"] = self._ctx_text(pu.condition()) if pu is not None and pu.condition() is not None else ""
                    spec["test_after"] = pv.performTestClause() is not None and "AFTER" in self._ctx_text(pv.performTestClause()).upper()
        return spec

    def _parse_statement(self, ctx: CobolParser.StatementContext) -> StatementIR | None:
        span = self._ctx_span(ctx)
        sid = self._next_stmt_id()

        if ctx.moveStatement() is not None:
            mv = ctx.moveStatement()
            targets: list[str] = []
            reads: list[str] = []
            exprs: list[ExpressionIR] = []
            if mv.moveToStatement() is not None:
                mto = mv.moveToStatement()
                if mto.moveToSendingArea() is not None:
                    e = self._build_expression(mto.moveToSendingArea())
                    if e:
                        exprs.append(e)
                        reads.extend(e.identifiers)
                targets = [self._base_identifier_name(i) for i in mto.identifier() if self._base_identifier_name(i)]
            elif mv.moveCorrespondingToStatement() is not None:
                mcorr = mv.moveCorrespondingToStatement()
                idents = self._extract_identifiers(mcorr)
                if idents:
                    reads.append(idents[0])
                    targets.extend(idents[1:])
            return StatementIR(
                id=sid, statement_type="MOVE", verb="MOVE",
                targets=targets, reads=reads, expressions=exprs, source_span=span,
            )

        if ctx.computeStatement() is not None:
            comp = ctx.computeStatement()
            stores = self._as_list(comp.computeStore())
            targets = [self._base_identifier_name(s.identifier()) for s in stores if s.identifier()]
            is_rounded = any(s.ROUNDED() is not None for s in stores)
            expr = self._build_expression(comp.arithmeticExpression())
            reads = expr.identifiers if expr else []
            size_err_stmts = (
                self._parse_statement_list(comp.onSizeErrorPhrase().statement())
                if comp.onSizeErrorPhrase() is not None
                else []
            )
            return StatementIR(
                id=sid, statement_type="COMPUTE", verb="COMPUTE",
                targets=targets, reads=reads,
                rounded=is_rounded,
                on_size_error=size_err_stmts,
                expressions=[expr] if expr else [],
                source_span=span,
            )

        for verb_attr, verb_name in (
            ("addStatement", "ADD"),
            ("subtractStatement", "SUBTRACT"),
            ("multiplyStatement", "MULTIPLY"),
            ("divideStatement", "DIVIDE"),
        ):
            node = getattr(ctx, verb_attr)()
            if node is not None:
                expr = self._build_expression(node)
                idents = expr.identifiers if expr else []
                raw_upper = expr.raw_text.upper() if expr else ""
                is_rounded = "ROUNDED" in raw_upper.split()
                size_err_stmts = (
                    self._parse_statement_list(node.onSizeErrorPhrase().statement())
                    if hasattr(node, "onSizeErrorPhrase") and node.onSizeErrorPhrase() is not None
                    else []
                )
                if "GIVING" in raw_upper and len(idents) >= 2:
                    giving_idx = raw_upper.find("GIVING")
                    before_txt = raw_upper[:giving_idx]
                    after_txt = raw_upper[giving_idx:]
                    reads_g = [i for i in idents if i in before_txt]
                    targets_g = [i for i in idents if i in after_txt and i not in reads_g] or idents[-1:]
                else:
                    reads_g = idents
                    targets_g = idents[-1:] if idents else []
                op_spec = self._extract_arithmetic_spec(verb_name, node)
                return StatementIR(
                    id=sid, statement_type=verb_name, verb=verb_name,
                    targets=targets_g,
                    reads=reads_g,
                    rounded=is_rounded,
                    operands_spec=op_spec,
                    on_size_error=size_err_stmts,
                    expressions=[expr] if expr else [],
                    source_span=span,
                )

        if ctx.ifStatement() is not None:
            ifs = ctx.ifStatement()
            cond = self._build_expression(ifs.condition())
            children: list[StatementIR] = []
            branches: list[BranchIR] = []
            if ifs.ifThen() is not None:
                then_stmts = self._parse_statement_list(ifs.ifThen().statement())
                children.extend(then_stmts)
                branches.append(
                    BranchIR(
                        kind="THEN",
                        condition=cond,
                        statements=then_stmts,
                        source_span=self._ctx_span(ifs.ifThen()),
                    )
                )
            if ifs.ifElse() is not None:
                else_stmts = self._parse_statement_list(ifs.ifElse().statement())
                children.extend(else_stmts)
                branches.append(
                    BranchIR(
                        kind="ELSE",
                        condition=None,
                        statements=else_stmts,
                        source_span=self._ctx_span(ifs.ifElse()),
                    )
                )
            return StatementIR(
                id=sid, statement_type="IF", verb="IF",
                reads=cond.identifiers if cond else [],
                condition=cond, branches=branches, children=children, source_span=span,
            )

        if ctx.evaluateStatement() is not None:
            ev = ctx.evaluateStatement()
            select_nodes = [*self._as_list(ev.evaluateSelect()), *self._as_list(ev.evaluateAlsoSelect())]
            sel_exprs = [e for e in (self._build_expression(s) for s in select_nodes) if e]
            children = []
            branches = []
            for when_ph in self._as_list(ev.evaluateWhenPhrase()):
                when_stmts = self._parse_statement_list(when_ph.statement())
                when_conds = [self._ctx_text(wc) for wc in self._as_list(when_ph.evaluateWhen())]
                when_expr = ExpressionIR(
                    raw_text=" | ".join(when_conds) if when_conds else "WHEN",
                    identifiers=self._collect_ast_identifiers(when_ph),
                )
                children.extend(when_stmts)
                branches.append(
                    BranchIR(
                        kind="WHEN",
                        condition=when_expr,
                        statements=when_stmts,
                        source_span=self._ctx_span(when_ph),
                    )
                )
            if ev.evaluateWhenOther() is not None:
                other_stmts = self._parse_statement_list(ev.evaluateWhenOther().statement())
                children.extend(other_stmts)
                branches.append(
                    BranchIR(
                        kind="WHEN_OTHER",
                        condition=ExpressionIR(raw_text="OTHER"),
                        statements=other_stmts,
                        source_span=self._ctx_span(ev.evaluateWhenOther()),
                    )
                )
            reads: list[str] = []
            for e in sel_exprs:
                reads.extend(e.identifiers)
            return StatementIR(
                id=sid, statement_type="EVALUATE", verb="EVALUATE",
                reads=reads, expressions=sel_exprs, branches=branches, children=children, source_span=span,
            )

        if ctx.performStatement() is not None:
            pf = ctx.performStatement()
            perform_targets: list[str] = []
            loop_spec: dict[str, Any] | None = None
            children: list[StatementIR] = []
            reads: list[str] = []
            cond: ExpressionIR | None = None

            if pf.performProcedureStatement() is not None:
                pp = pf.performProcedureStatement()
                perform_targets = [self._ctx_text(pn).upper() for pn in pp.procedureName()]
                if pp.performType() is not None:
                    loop_spec = self._extract_perform_type_spec(pp.performType(), "PROCEDURE_LOOP")
                    cond = self._build_expression(pp.performType())
                    if cond:
                        reads.extend(cond.identifiers)
            elif pf.performInlineStatement() is not None:
                pi = pf.performInlineStatement()
                children = self._parse_statement_list(pi.statement())
                if pi.performType() is not None:
                    loop_spec = self._extract_perform_type_spec(pi.performType(), "INLINE_LOOP")
                    cond = self._build_expression(pi.performType())
                    if cond:
                        reads.extend(cond.identifiers)

            return StatementIR(
                id=sid, statement_type="PERFORM", verb="PERFORM",
                reads=reads, condition=cond, loop_spec=loop_spec,
                perform_targets=perform_targets, children=children, source_span=span,
            )

        if ctx.goToStatement() is not None:
            gt = ctx.goToStatement()
            raw = self._ctx_text(gt).upper()
            is_dep = gt.goToDependingOnStatement() is not None
            targets_gt = [tok for tok in raw.replace("GO TO", "").replace("GOTO", "").split() if tok not in ("DEPENDING", "ON")]
            return StatementIR(
                id=sid,
                statement_type="GO_TO",
                verb="GO TO",
                support_status=SupportClassification.PARTIAL,
                support_note="Control-flow jump requires structured refactoring during Java migration.",
                goto_targets=targets_gt[:1] if not is_dep else targets_gt,
                source_span=span,
            )

        if ctx.callStatement() is not None:
            cs = ctx.callStatement()
            callee = self._ctx_text(cs.literal()).strip("'\"") if cs.literal() else self._ctx_text(cs.identifier()).upper()
            using_reads = []
            if cs.callUsingPhrase() is not None:
                e = self._build_expression(cs.callUsingPhrase())
                if e:
                    using_reads = e.identifiers
            return StatementIR(
                id=sid, statement_type="CALL", verb="CALL",
                call_target=callee.upper(), reads=using_reads, source_span=span,
            )

        # File I/O statements
        for attr, st_type, verb in (
            ("openStatement", "OPEN", "OPEN"),
            ("closeStatement", "CLOSE", "CLOSE"),
            ("readStatement", "READ", "READ"),
            ("writeStatement", "WRITE", "WRITE"),
            ("rewriteStatement", "REWRITE", "REWRITE"),
        ):
            node = getattr(ctx, attr)()
            if node is not None:
                expr = self._build_expression(node)
                file_target = None
                if hasattr(node, "fileName") and node.fileName():
                    fn = node.fileName()
                    file_target = self._ctx_text(fn[0] if isinstance(fn, list) else fn).upper()
                elif expr and expr.identifiers:
                    file_target = expr.identifiers[0]
                return StatementIR(
                    id=sid, statement_type=st_type, verb=verb,
                    file_target=file_target,
                    reads=expr.identifiers if expr else [],
                    expressions=[expr] if expr else [],
                    source_span=span,
                )

        # Console / String / Initialize / Search statements
        for attr, st_type, verb, status in (
            ("acceptStatement", "ACCEPT", "ACCEPT", SupportClassification.SUPPORTED),
            ("displayStatement", "DISPLAY", "DISPLAY", SupportClassification.SUPPORTED),
            ("stringStatement", "STRING", "STRING", SupportClassification.SUPPORTED),
            ("unstringStatement", "UNSTRING", "UNSTRING", SupportClassification.SUPPORTED),
            ("inspectStatement", "INSPECT", "INSPECT", SupportClassification.PARTIAL),
            ("initializeStatement", "INITIALIZE", "INITIALIZE", SupportClassification.SUPPORTED),
            ("searchStatement", "SEARCH", "SEARCH", SupportClassification.PARTIAL),
            ("stopStatement", "STOP_RUN", "STOP", SupportClassification.SUPPORTED),
            ("gobackStatement", "GOBACK", "GOBACK", SupportClassification.SUPPORTED),
            ("exitStatement", "EXIT", "EXIT", SupportClassification.SUPPORTED),
            ("continueStatement", "CONTINUE", "CONTINUE", SupportClassification.SUPPORTED),
            ("setStatement", "SET", "SET", SupportClassification.SUPPORTED),
        ):
            node = getattr(ctx, attr)()
            if node is not None:
                expr = self._build_expression(node)
                idents = expr.identifiers if expr else []
                targets = idents[:1] if st_type in ("ACCEPT", "INITIALIZE", "SET") and idents else []
                op_spec = None
                if st_type == "DISPLAY" and hasattr(node, "displayOperand"):
                    op_spec = {
                        "operands": [self._ctx_text(op) for op in self._as_list(node.displayOperand())]
                    }
                return StatementIR(
                    id=sid, statement_type=st_type, verb=verb,
                    support_status=status,
                    support_note=(
                        f"{verb} has complex multi-phrase semantics requiring equivalence verification."
                        if status == SupportClassification.PARTIAL
                        else None
                    ),
                    targets=targets,
                    reads=idents,
                    operands_spec=op_spec,
                    expressions=[expr] if expr else [],
                    source_span=span,
                )

        # Explicitly unsupported or partial mainframe constructs
        if ctx.execCicsStatement() is not None:
            return StatementIR(
                id=sid, statement_type="EXEC_CICS", verb="EXEC CICS",
                support_status=SupportClassification.UNSUPPORTED,
                support_note="CICS transaction/BMS subsystem requires manual service boundary stubbing.",
                source_span=span,
            )

        if ctx.execSqlStatement() is not None:
            return StatementIR(
                id=sid, statement_type="EXEC_SQL", verb="EXEC SQL",
                support_status=SupportClassification.PARTIAL,
                support_note="Embedded SQL requires repository interface extraction.",
                source_span=span,
            )

        if ctx.execSqlImsStatement() is not None:
            return StatementIR(
                id=sid, statement_type="EXEC_DLI", verb="EXEC DLI/IMS",
                support_status=SupportClassification.UNSUPPORTED,
                support_note="IMS hierarchical database calls are unsupported.",
                source_span=span,
            )

        if ctx.alterStatement() is not None:
            return StatementIR(
                id=sid, statement_type="ALTER", verb="ALTER",
                support_status=SupportClassification.UNSUPPORTED,
                support_note="Self-modifying ALTER control flow is unsupported and blocked.",
                source_span=span,
            )

        if ctx.sortStatement() is not None or ctx.mergeStatement() is not None:
            verb = "SORT" if ctx.sortStatement() is not None else "MERGE"
            return StatementIR(
                id=sid, statement_type=verb, verb=verb,
                support_status=SupportClassification.PARTIAL,
                support_note=f"{verb} procedural I/O exits require explicit adapter review.",
                source_span=span,
            )

        # Fallback for valid but less common statements (DELETE, START, CANCEL, etc.)
        raw_txt = self._ctx_text(ctx)
        verb_tok = raw_txt.split()[0].upper() if raw_txt else "UNKNOWN"
        return StatementIR(
            id=sid, statement_type="OTHER", verb=verb_tok,
            support_status=SupportClassification.PARTIAL,
            support_note=f"Statement verb '{verb_tok}' captured in IR; verify migration mapping.",
            source_span=span,
        )
