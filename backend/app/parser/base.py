"""Abstract parser adapter interface decoupling LEGACYX from specific parser engines."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.ingestion.format_detector import SourceFormat
from app.parser.schemas import LineOrigin, ParserResult


class CobolParserAdapter(ABC):
    """Pluggable COBOL parser contract.

    Implementations (e.g., cobol-py ANTLR4, ProLeap Java service, GnuCOBOL)
    must parse a preprocessed compilation unit into a parser-independent ProgramIR
    while preserving source file, line, and column provenance.
    """

    parser_name: str
    parser_version: str

    @abstractmethod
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
        """Parse a COBOL compilation unit and return a ParserResult."""
