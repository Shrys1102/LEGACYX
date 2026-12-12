"""CobolParserAdapter implementation backed by cobol-py (ANTLR4 ProLeap port)."""

from __future__ import annotations

import concurrent.futures
import time

from antlr4 import CommonTokenStream, InputStream
from antlr4.atn.PredictionMode import PredictionMode
from antlr4.error.ErrorListener import ErrorListener
from antlr4.error.ErrorStrategy import DefaultErrorStrategy
from cobol_py import (
    CobolLexer,
    CobolParser,
    CobolParserParams,
    CobolPreprocessorImpl,
    CobolSourceFormatEnum,
    __version__ as cobol_py_version,
)
from cobol_py._antlr_patch import patch_context

from app.ingestion.format_detector import SourceFormat
from app.parser.ast_builder import CobolIRBuilder
from app.parser.base import CobolParserAdapter
from app.parser.schemas import LineOrigin, ParserDiagnostic, ParserResult, SourceLocation


class _CollectingErrorListener(ErrorListener):
    """Collects ANTLR4 lexer/parser syntax errors with exact mapped line/column."""

    def __init__(
        self,
        *,
        phase: str,
        entry_filename: str,
        pp_to_origin: dict[int, LineOrigin],
    ) -> None:
        self.phase = phase
        self.entry_filename = entry_filename
        self.pp_to_origin = pp_to_origin
        self.diagnostics: list[ParserDiagnostic] = []

    def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):  # noqa: N802
        origin = self.pp_to_origin.get(max(1, int(line)))
        file_name = origin.file if origin else self.entry_filename
        mapped_line = origin.line if origin else max(1, int(line))
        token_text = getattr(offendingSymbol, "text", None) if offendingSymbol else None

        self.diagnostics.append(
            ParserDiagnostic(
                severity="ERROR",
                code=f"{self.phase}_SYNTAX_ERROR",
                message=str(msg),
                location=SourceLocation(
                    file=file_name,
                    line=mapped_line,
                    column=int(column) if column is not None else 0,
                ),
                offending_token=token_text,
                phase="LEXER" if self.phase == "LEXER" else "PARSER",
            )
        )


def _build_pp_origin_map(
    expanded_source: str,
    source_format: SourceFormat,
    origin_by_line: dict[int, LineOrigin] | None,
    entry_filename: str,
) -> dict[int, LineOrigin]:
    """Track line shifts when fixed-format '-' continuation lines are merged."""
    raw_lines = expanded_source.splitlines()
    pp_map: dict[int, LineOrigin] = {}
    pp_line = 0

    for idx, line in enumerate(raw_lines, start=1):
        origin = (
            origin_by_line.get(idx)
            if origin_by_line
            else LineOrigin(file=entry_filename, line=idx, original_text=line)
        )
        is_cont = source_format == SourceFormat.FIXED and len(line) >= 7 and line[6] == "-"
        if not is_cont or pp_line == 0:
            pp_line += 1
            if origin:
                pp_map[pp_line] = origin
    return pp_map


class CobolPyParserAdapter(CobolParserAdapter):
    """COBOL parser adapter powered by cobol-py (ANTLR4 Cobol.g4)."""

    parser_name = "cobol-py-antlr4"
    parser_version = cobol_py_version

    def _run_parse(
        self,
        *,
        source_text: str,
        entry_filename: str,
        source_format: SourceFormat,
        source_sha256: str,
        origin_by_line: dict[int, LineOrigin] | None,
    ) -> ParserResult:
        started = time.perf_counter()
        cobol_fmt = (
            CobolSourceFormatEnum.FREE
            if source_format == SourceFormat.FREE
            else CobolSourceFormatEnum.FIXED
        )
        params = CobolParserParams(format=cobol_fmt, ignore_syntax_errors=True)

        pp_to_origin = _build_pp_origin_map(source_text, source_format, origin_by_line, entry_filename)
        preprocessed = CobolPreprocessorImpl().process(source_text, params)

        lexer = CobolLexer(InputStream(preprocessed))
        lex_listener = _CollectingErrorListener(
            phase="LEXER", entry_filename=entry_filename, pp_to_origin=pp_to_origin
        )
        lexer.removeErrorListeners()
        lexer.addErrorListener(lex_listener)

        tokens = CommonTokenStream(lexer)
        parser = CobolParser(tokens)
        sll_listener = _CollectingErrorListener(
            phase="PARSER", entry_filename=entry_filename, pp_to_origin=pp_to_origin
        )
        parser.removeErrorListeners()
        parser.addErrorListener(sll_listener)
        parser._interp.predictionMode = PredictionMode.SLL
        parser._errHandler = DefaultErrorStrategy()
        with patch_context():
            tree = parser.startRule()

        parse_diagnostics = sll_listener.diagnostics
        if parse_diagnostics:
            parse_listener = _CollectingErrorListener(
                phase="PARSER", entry_filename=entry_filename, pp_to_origin=pp_to_origin
            )
            parser.getTokenStream().seek(0)
            parser.reset()
            parser.removeErrorListeners()
            parser.addErrorListener(parse_listener)
            parser._interp.predictionMode = PredictionMode.LL
            parser._errHandler = DefaultErrorStrategy()
            with patch_context():
                tree = parser.startRule()
            parse_diagnostics = parse_listener.diagnostics

        diagnostics = [*lex_listener.diagnostics, *parse_diagnostics]

        builder = CobolIRBuilder(
            tokens=tokens,
            entry_filename=entry_filename,
            source_format=source_format.value,
            parser_name=self.parser_name,
            parser_version=self.parser_version,
            source_sha256=source_sha256,
            pp_to_origin=pp_to_origin,
        )
        program_ir, visitor_diags = builder.build(tree)
        diagnostics.extend(visitor_diags)

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        has_errors = any(d.severity == "ERROR" for d in diagnostics)
        return ParserResult(
            parser_name=self.parser_name,
            parser_version=self.parser_version,
            success=not has_errors,
            program_ir=program_ir,
            diagnostics=diagnostics,
            parse_duration_ms=elapsed_ms,
        )

    def parse(
        self,
        *,
        source_text: str,
        entry_filename: str,
        source_format: SourceFormat,
        source_sha256: str,
        origin_by_line: dict[int, LineOrigin] | None = None,
        timeout_seconds: int = 30,
    ) -> ParserResult:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(
                self._run_parse,
                source_text=source_text,
                entry_filename=entry_filename,
                source_format=source_format,
                source_sha256=source_sha256,
                origin_by_line=origin_by_line,
            )
            try:
                return future.result(timeout=timeout_seconds)
            except concurrent.futures.TimeoutError:
                return ParserResult(
                    parser_name=self.parser_name,
                    parser_version=self.parser_version,
                    success=False,
                    program_ir=None,
                    diagnostics=[
                        ParserDiagnostic(
                            severity="ERROR",
                            code="PARSER_TIMEOUT",
                            message=f"COBOL parsing exceeded {timeout_seconds}s timeout.",
                            location=SourceLocation(file=entry_filename, line=1, column=0),
                            phase="PARSER",
                        )
                    ],
                    parse_duration_ms=timeout_seconds * 1000,
                )
