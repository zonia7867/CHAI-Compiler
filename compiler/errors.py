"""Structured compiler error types with source line and column metadata."""

from __future__ import annotations


class ChaiError(Exception):
    """Base exception for all CHAI compiler and VM errors."""

    phase: str = "Compiler"

    def __init__(
        self,
        message: str,
        line: int | None = None,
        column: int | None = None,
        lexeme: str | None = None,
    ) -> None:
        self.message = message
        self.line = line
        self.column = column
        self.lexeme = lexeme
        super().__init__(self.format_message())

    def format_message(self) -> str:
        if self.line is not None and self.column is not None:
            return f"[{self.phase} Error] Line {self.line}, Column {self.column}: {self.message}"
        if self.line is not None:
            return f"[{self.phase} Error] Line {self.line}: {self.message}"
        return f"[{self.phase} Error] {self.message}"


class LexicalError(ChaiError):
    """Raised when the lexer encounters invalid characters or malformed literals/comments."""

    phase = "Lexical"


class ParseError(ChaiError):
    """Raised when the parser encounters a syntax violation."""

    phase = "Syntax"


class SemanticError(ChaiError):
    """Raised during static semantic analysis and type checking."""

    phase = "Semantic"


class VMRuntimeError(ChaiError):
    """Raised during execution in the CHAI virtual machine."""

    phase = "Runtime"
