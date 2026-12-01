"""Token types, reserved keywords, and Token dataclass for CHAI."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto


class TokenType(Enum):
    """All terminal token categories in the CHAI language."""

    # Program & Function Keywords
    RECIPE = auto()
    METHOD = auto()
    RETURN = auto()
    VOID = auto()

    # Variable & Assignment Keywords
    INGREDIENT = auto()
    SET = auto()

    # Data Type Keywords
    WHOLE = auto()
    DECIMAL = auto()
    LETTER = auto()
    TEXT = auto()
    BOOLEAN = auto()

    # Boolean Literal Keywords
    TRUE = auto()
    FALSE = auto()

    # Conditional Keywords
    IF = auto()
    OTHERWISE = auto()
    CHOOSE = auto()
    CASE = auto()
    DEFAULT = auto()
    BREAK = auto()

    # Loop Keywords
    REPEAT = auto()
    WHILE = auto()
    DO = auto()

    # Input / Output Keywords
    TAKE = auto()
    SERVE = auto()

    # Logical Operator Keywords
    AND = auto()
    OR = auto()
    NOT = auto()

    # Identifiers & Literals
    IDENTIFIER = auto()
    WHOLE_LIT = auto()
    DECIMAL_LIT = auto()
    LETTER_LIT = auto()
    TEXT_LIT = auto()

    # Arithmetic Operators
    PLUS = auto()
    MINUS = auto()
    STAR = auto()
    SLASH = auto()
    PERCENT = auto()

    # Relational & Equality Operators
    GT = auto()
    LT = auto()
    GTE = auto()
    LTE = auto()
    EQ = auto()
    NEQ = auto()

    # Assignment Operator
    ASSIGN = auto()

    # Delimiters & Punctuation
    LPAREN = auto()
    RPAREN = auto()
    LBRACE = auto()
    RBRACE = auto()
    LBRACKET = auto()
    RBRACKET = auto()
    SEMICOLON = auto()
    COMMA = auto()
    COLON = auto()

    # End of Input
    EOF = auto()


KEYWORDS: dict[str, TokenType] = {
    "RECIPE": TokenType.RECIPE,
    "METHOD": TokenType.METHOD,
    "RETURN": TokenType.RETURN,
    "VOID": TokenType.VOID,
    "INGREDIENT": TokenType.INGREDIENT,
    "SET": TokenType.SET,
    "WHOLE": TokenType.WHOLE,
    "DECIMAL": TokenType.DECIMAL,
    "LETTER": TokenType.LETTER,
    "TEXT": TokenType.TEXT,
    "BOOLEAN": TokenType.BOOLEAN,
    "TRUE": TokenType.TRUE,
    "FALSE": TokenType.FALSE,
    "IF": TokenType.IF,
    "OTHERWISE": TokenType.OTHERWISE,
    "CHOOSE": TokenType.CHOOSE,
    "CASE": TokenType.CASE,
    "DEFAULT": TokenType.DEFAULT,
    "BREAK": TokenType.BREAK,
    "REPEAT": TokenType.REPEAT,
    "WHILE": TokenType.WHILE,
    "DO": TokenType.DO,
    "TAKE": TokenType.TAKE,
    "SERVE": TokenType.SERVE,
    "AND": TokenType.AND,
    "OR": TokenType.OR,
    "NOT": TokenType.NOT,
}

SINGLE_CHAR_TOKENS: dict[str, TokenType] = {
    "+": TokenType.PLUS,
    "-": TokenType.MINUS,
    "*": TokenType.STAR,
    "/": TokenType.SLASH,
    "%": TokenType.PERCENT,
    "(": TokenType.LPAREN,
    ")": TokenType.RPAREN,
    "{": TokenType.LBRACE,
    "}": TokenType.RBRACE,
    "[": TokenType.LBRACKET,
    "]": TokenType.RBRACKET,
    ";": TokenType.SEMICOLON,
    ",": TokenType.COMMA,
    ":": TokenType.COLON,
}


@dataclass(frozen=True)
class Token:
    """Represents a single lexical token with source position metadata."""

    token_type: TokenType
    lexeme: str
    line: int
    column: int
    literal: object = None

    def __repr__(self) -> str:
        return (
            f"Token({self.token_type.name}, {self.lexeme!r}, "
            f"line={self.line}, col={self.column})"
        )
