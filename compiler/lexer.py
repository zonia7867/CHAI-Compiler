"""Handwritten index-based lexer (scanner) for the CHAI language."""

from __future__ import annotations

from compiler.errors import LexicalError
from compiler.tokens import KEYWORDS, SINGLE_CHAR_TOKENS, Token, TokenType

ESCAPE_MAP: dict[str, str] = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "\\": "\\",
    "'": "'",
    '"': '"',
    "0": "\0",
}


def _is_ascii_digit(ch: str) -> bool:
    return "0" <= ch <= "9"


def _is_ident_start(ch: str) -> bool:
    return ("a" <= ch <= "z") or ("A" <= ch <= "Z") or ch == "_"


def _is_ident_part(ch: str) -> bool:
    return _is_ident_start(ch) or _is_ascii_digit(ch)


class Lexer:
    """Converts CHAI source text into a list of Tokens with line/column positions."""

    def __init__(self, source: str) -> None:
        self.source = source.replace("\r\n", "\n")
        self.length = len(self.source)
        self.index = 0
        self.line = 1
        self.column = 1

    def _is_at_end(self) -> bool:
        return self.index >= self.length

    def _peek(self, offset: int = 0) -> str:
        pos = self.index + offset
        if pos >= self.length:
            return "\0"
        return self.source[pos]

    def _advance(self) -> str:
        ch = self.source[self.index]
        self.index += 1
        if ch == "\n":
            self.line += 1
            self.column = 1
        else:
            self.column += 1
        return ch

    def _match(self, expected: str) -> bool:
        if self._is_at_end() or self.source[self.index] != expected:
            return False
        self._advance()
        return True

    def tokenize(self) -> list[Token]:
        """Scan the entire source string and return all tokens ending with EOF."""
        tokens: list[Token] = []
        while not self._is_at_end():
            self._skip_whitespace_and_comments()
            if self._is_at_end():
                break
            tokens.append(self._scan_token())

        tokens.append(Token(TokenType.EOF, "", self.line, self.column))
        return tokens

    def _skip_whitespace_and_comments(self) -> None:
        while not self._is_at_end():
            ch = self._peek()
            if ch in (" ", "\t", "\r", "\n"):
                self._advance()
            elif ch == "/" and self._peek(1) == "/":
                self._advance()
                self._advance()
                while not self._is_at_end() and self._peek() != "\n":
                    self._advance()
            elif ch == "/" and self._peek(1) == "*":
                start_line, start_col = self.line, self.column
                self._advance()
                self._advance()
                closed = False
                while not self._is_at_end():
                    if self._peek() == "*" and self._peek(1) == "/":
                        self._advance()
                        self._advance()
                        closed = True
                        break
                    self._advance()
                if not closed:
                    raise LexicalError(
                        "Unterminated multi-line comment",
                        start_line,
                        start_col,
                        "/*",
                    )
            else:
                break

    def _scan_token(self) -> Token:
        start_index = self.index
        start_line = self.line
        start_col = self.column
        ch = self._advance()

        if _is_ident_start(ch):
            return self._scan_identifier_or_keyword(start_index, start_line, start_col)

        if _is_ascii_digit(ch):
            return self._scan_number(start_index, start_line, start_col)

        if ch == '"':
            return self._scan_text(start_index, start_line, start_col)

        if ch == "'":
            return self._scan_letter(start_index, start_line, start_col)

        # Two-character / single-character relational and assignment operators (longest match)
        if ch == "=":
            if self._match("="):
                return Token(TokenType.EQ, "==", start_line, start_col)
            return Token(TokenType.ASSIGN, "=", start_line, start_col)

        if ch == "<":
            if self._match("="):
                return Token(TokenType.LTE, "<=", start_line, start_col)
            return Token(TokenType.LT, "<", start_line, start_col)

        if ch == ">":
            if self._match("="):
                return Token(TokenType.GTE, ">=", start_line, start_col)
            return Token(TokenType.GT, ">", start_line, start_col)

        if ch == "!":
            if self._match("="):
                return Token(TokenType.NEQ, "!=", start_line, start_col)
            raise LexicalError(
                "Unexpected character '!' (use '!=' for inequality or 'NOT' for negation)",
                start_line,
                start_col,
                "!",
            )

        if ch in SINGLE_CHAR_TOKENS:
            return Token(SINGLE_CHAR_TOKENS[ch], ch, start_line, start_col)

        if ch == ".":
            raise LexicalError(
                "Malformed number or unexpected '.'",
                start_line,
                start_col,
                ".",
            )

        raise LexicalError(
            f"Invalid character {ch!r}",
            start_line,
            start_col,
            ch,
        )

    def _scan_identifier_or_keyword(
        self, start_index: int, start_line: int, start_col: int
    ) -> Token:
        while not self._is_at_end() and _is_ident_part(self._peek()):
            self._advance()
        lexeme = self.source[start_index : self.index]
        token_type = KEYWORDS.get(lexeme, TokenType.IDENTIFIER)
        literal: object = None
        if token_type == TokenType.TRUE:
            literal = True
        elif token_type == TokenType.FALSE:
            literal = False
        return Token(token_type, lexeme, start_line, start_col, literal)

    def _scan_number(
        self, start_index: int, start_line: int, start_col: int
    ) -> Token:
        while not self._is_at_end() and _is_ascii_digit(self._peek()):
            self._advance()

        is_decimal = False
        if self._peek() == ".":
            if not _is_ascii_digit(self._peek(1)):
                self._advance()
                bad_lexeme = self.source[start_index : self.index]
                raise LexicalError(
                    f"Malformed decimal literal {bad_lexeme!r}: expected digits after '.'",
                    start_line,
                    start_col,
                    bad_lexeme,
                )
            is_decimal = True
            self._advance()  # consume '.'
            while not self._is_at_end() and _is_ascii_digit(self._peek()):
                self._advance()

        if self._peek() == ".":
            self._advance()
            bad_lexeme = self.source[start_index : self.index]
            raise LexicalError(
                f"Malformed number {bad_lexeme!r}: multiple decimal points",
                start_line,
                start_col,
                bad_lexeme,
            )

        if _is_ident_start(self._peek()):
            while not self._is_at_end() and _is_ident_part(self._peek()):
                self._advance()
            bad_lexeme = self.source[start_index : self.index]
            raise LexicalError(
                f"Malformed number or invalid identifier {bad_lexeme!r}",
                start_line,
                start_col,
                bad_lexeme,
            )

        lexeme = self.source[start_index : self.index]
        if is_decimal:
            return Token(TokenType.DECIMAL_LIT, lexeme, start_line, start_col, float(lexeme))
        return Token(TokenType.WHOLE_LIT, lexeme, start_line, start_col, int(lexeme))

    def _read_escaped_char(self, start_line: int, start_col: int, context: str) -> str:
        esc_line, esc_col = self.line, self.column
        self._advance()  # consume '\\'
        if self._is_at_end() or self._peek() == "\n":
            raise LexicalError(f"Unterminated {context}", start_line, start_col)
        esc = self._advance()
        if esc not in ESCAPE_MAP:
            raise LexicalError(
                f"Invalid escape sequence '\\{esc}' in {context}",
                esc_line,
                esc_col,
                f"\\{esc}",
            )
        return ESCAPE_MAP[esc]

    def _scan_text(
        self, start_index: int, start_line: int, start_col: int
    ) -> Token:
        chars: list[str] = []
        while not self._is_at_end():
            ch = self._peek()
            if ch == '"':
                self._advance()
                lexeme = self.source[start_index : self.index]
                return Token(
                    TokenType.TEXT_LIT,
                    lexeme,
                    start_line,
                    start_col,
                    "".join(chars),
                )
            if ch == "\n":
                raise LexicalError(
                    "Unterminated text literal (newline before closing '\"')",
                    start_line,
                    start_col,
                )
            if ch == "\\":
                chars.append(self._read_escaped_char(start_line, start_col, "text literal"))
            else:
                chars.append(self._advance())

        raise LexicalError("Unterminated text literal", start_line, start_col)

    def _scan_letter(
        self, start_index: int, start_line: int, start_col: int
    ) -> Token:
        if self._is_at_end() or self._peek() == "\n":
            raise LexicalError("Unterminated letter literal", start_line, start_col)
        if self._peek() == "'":
            self._advance()
            raise LexicalError("Empty letter literal ''", start_line, start_col, "''")

        if self._peek() == "\\":
            value = self._read_escaped_char(start_line, start_col, "letter literal")
        else:
            value = self._advance()

        if self._is_at_end() or self._peek() == "\n":
            raise LexicalError("Unterminated letter literal", start_line, start_col)

        if self._peek() != "'":
            while not self._is_at_end() and self._peek() not in ("'", "\n"):
                self._advance()
            if self._peek() == "'":
                self._advance()
            bad_lexeme = self.source[start_index : self.index]
            raise LexicalError(
                f"Letter literal must contain a single character: {bad_lexeme!r}",
                start_line,
                start_col,
                bad_lexeme,
            )

        self._advance()  # consume closing '\''
        lexeme = self.source[start_index : self.index]
        return Token(TokenType.LETTER_LIT, lexeme, start_line, start_col, value)
