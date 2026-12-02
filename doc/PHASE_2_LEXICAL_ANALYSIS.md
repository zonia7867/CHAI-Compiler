# Phase 2: Lexical Analysis

This document describes the lexical analyzer (`compiler/lexer.py`), token specification (`compiler/tokens.py`), error reporting (`compiler/errors.py`), regular-expression rules, and DFA/state-transition models for CHAI.

---

## 1. Scanner Architecture and Lookahead Strategy

CHAI uses a **handwritten, index-based single-pass scanner** (`Lexer`) over the full in-memory source string rather than a multi-buffer I/O system:

- **CRLF Normalization:** On initialization, `\r\n` is normalized to `\n` so line and column numbers remain identical across Windows and POSIX line endings.
- **Cursor State:** The scanner tracks `index` (0-based character offset), `line` (1-based), and `column` (1-based).
- **Lookahead Primitives:**
  - `_peek(offset=0)`: returns `source[index + offset]` without advancing (`"\0"` at EOF). At most 1–2 characters of lookahead are ever needed (e.g., checking `//` or `/*`, or checking whether `.` in a number is followed by a digit).
  - `_advance()`: consumes and returns the current character, incrementing `line` and resetting `column = 1` on `'\n'`, otherwise incrementing `column`.
  - `_match(expected)`: conditionally consumes `expected` if it matches the next character, implementing maximal munch for two-character operators (`==`, `<=`, `>=`, `!=`).
- **Token Metadata:** Every emitted `Token` stores `token_type` (`TokenType`), `lexeme` (exact original slice from source), `line`, `column`, and `literal` (optional decoded Python value for literals).
- **EOF Handling:** After all tokens are scanned, `tokenize()` appends a final `Token(TokenType.EOF, "", line, column)`.

---

## 2. Regular Expressions and Token Categories

| Category | Token(s) | Regular Expression / Rule |
| :--- | :--- | :--- |
| Whitespace *(skipped)* | — | `[ \t\r\n]+` |
| Single-line comment *(skipped)* | — | `//[^\n]*` |
| Multi-line comment *(skipped)* | — | `/\*([^*]|\*+[^*/])*\*+/` (non-nesting) |
| Keywords (27, case-sensitive) | `RECIPE`, `METHOD`, `RETURN`, `VOID`, `INGREDIENT`, `SET`, `WHOLE`, `DECIMAL`, `LETTER`, `TEXT`, `BOOLEAN`, `TRUE`, `FALSE`, `IF`, `OTHERWISE`, `CHOOSE`, `CASE`, `DEFAULT`, `BREAK`, `REPEAT`, `WHILE`, `DO`, `TAKE`, `SERVE`, `AND`, `OR`, `NOT` | Exact uppercase match after scanning `[A-Za-z_][A-Za-z0-9_]*` |
| Identifiers | `IDENTIFIER` | `[A-Za-z_][A-Za-z0-9_]*` (when not in `KEYWORDS`) |
| Whole literals | `WHOLE_LIT` | `[0-9]+` |
| Decimal literals | `DECIMAL_LIT` | `[0-9]+\.[0-9]+` |
| Letter literals | `LETTER_LIT` | `'([^'\\\n]|\\[ntr\\'"0])'` |
| Text literals | `TEXT_LIT` | `"([^"\\\n]|\\[ntr\\'"0])*"` |
| Arithmetic operators | `PLUS`, `MINUS`, `STAR`, `SLASH`, `PERCENT` | `\+`, `-`, `\*`, `/`, `%` |
| Relational & Equality | `GT`, `LT`, `GTE`, `LTE`, `EQ`, `NEQ` | `>`, `<`, `>=`, `<=`, `==`, `!=` |
| Assignment | `ASSIGN` | `=` |
| Delimiters | `LPAREN`, `RPAREN`, `LBRACE`, `RBRACE`, `LBRACKET`, `RBRACKET`, `SEMICOLON`, `COMMA`, `COLON` | `\(`, `\)`, `\{`, `\}`, `\[`, `\]`, `;`, `,`, `:` |
| End of file | `EOF` | End of input stream |

### Longest-Match (Maximal Munch) Rules

- `=` checks for a following `=` → `EQ` (`==`) vs `ASSIGN` (`=`).
- `<` checks for a following `=` → `LTE` (`<=`) vs `LT` (`<`).
- `>` checks for a following `=` → `GTE` (`>=`) vs `GT` (`>`).
- `!` requires a following `=` → `NEQ` (`!=`), otherwise raises `LexicalError`.
- `/` checks for `/` (single-line comment) or `*` (multi-line comment) in `_skip_whitespace_and_comments()`, otherwise emits `SLASH` (`/`).
- `[0-9]+` peeks at `.` followed by `[0-9]` to consume a full `DECIMAL_LIT` rather than stopping at `WHOLE_LIT`.

---

## 3. DFA / State-Transition Models

### 3.1 Identifiers and Keywords

1. **Start → `IDENT`:** on `[A-Za-z_]`.
2. **`IDENT` → `IDENT`:** on `[A-Za-z0-9_]`.
3. **Accept (`IDENT`):** on any non-identifier character; look up `lexeme` in `KEYWORDS` (case-sensitive). Exact uppercase matches emit the corresponding keyword token (`RECIPE`, `TRUE`, etc.); everything else (e.g., `recipe`, `Main`, `age`) emits `IDENTIFIER`.

```mermaid
stateDiagram-v2
    [*] --> Start
    Start --> Ident : "[A-Za-z_]"
    Ident --> Ident : "[A-Za-z0-9_]"
    Ident --> KeywordOrId : "other (retract)"
    KeywordOrId --> [*] : "if in KEYWORDS -> KEYWORD else IDENTIFIER"
```

### 3.2 Numeric Literals (`WHOLE_LIT` and `DECIMAL_LIT`)

1. **Start → `INT`:** on `[0-9]`.
2. **`INT` → `INT`:** on `[0-9]`.
3. **`INT` → `DOT`:** on `.` when next char is `[0-9]`; otherwise if `.` is followed by non-digit, raise `LexicalError` (`Malformed decimal literal`).
4. **`DOT` / `DEC` → `DEC`:** on `[0-9]`.
5. **Validation on termination:** if next char is `.` (e.g., `3.14.5`) or `[A-Za-z_]` (e.g., `123abc`), raise `LexicalError`. Otherwise accept `WHOLE_LIT` (from `INT`) or `DECIMAL_LIT` (from `DEC`).

```mermaid
stateDiagram-v2
    [*] --> Start
    Start --> Int : "[0-9]"
    Int --> Int : "[0-9]"
    Int --> Dot : "'.' (lookahead [0-9])"
    Int --> Error : "'.' (non-digit) or [A-Za-z_]"
    Dot --> Dec : "[0-9]"
    Dec --> Dec : "[0-9]"
    Dec --> Error : "'.' or [A-Za-z_]"
    Int --> AcceptWhole : "delimiter/op/ws"
    Dec --> AcceptDecimal : "delimiter/op/ws"
```

### 3.3 Operators (`=`, `==`, `<`, `<=`, `>`, `>=`, `!=`)

```mermaid
stateDiagram-v2
    [*] --> Start
    Start --> Eq1 : "'='"
    Eq1 --> EQ : "'='"
    Eq1 --> ASSIGN : "other (retract)"

    Start --> Lt1 : "'<'"
    Lt1 --> LTE : "'='"
    Lt1 --> LT : "other (retract)"

    Start --> Gt1 : "'>'"
    Gt1 --> GTE : "'='"
    Gt1 --> GT : "other (retract)"

    Start --> Bang : "'!'"
    Bang --> NEQ : "'='"
    Bang --> Error : "other -> LexicalError"
```

### 3.4 `TEXT` String Literals (`"..."`)

```mermaid
stateDiagram-v2
    [*] --> Start
    Start --> InText : "'\"'"
    InText --> InText : "char not in '\"', '\\', '\\n'"
    InText --> Escape : "'\\'"
    Escape --> InText : "n, t, r, \\, ', \", 0"
    Escape --> Error : "other / newline / EOF"
    InText --> AcceptText : "'\"'"
    InText --> Error : "newline or EOF"
```

### 3.5 `LETTER` Character Literals (`'...'`)

```mermaid
stateDiagram-v2
    [*] --> Start
    Start --> OpenQuote : "'\''"
    OpenQuote --> Error : "'\'' (empty) or newline or EOF"
    OpenQuote --> Escape : "'\\'"
    OpenQuote --> GotChar : "other char"
    Escape --> GotChar : "n, t, r, \\, ', \", 0"
    Escape --> Error : "invalid escape / newline / EOF"
    GotChar --> AcceptLetter : "'\''"
    GotChar --> Error : "not '\'' (multi-char / unterminated)"
```

### 3.6 Comments (`//` and `/* ... */`)

```mermaid
stateDiagram-v2
    [*] --> Start
    Start --> Slash : "'/'"
    Slash --> LineComment : "'/'"
    LineComment --> LineComment : "not '\\n' and not EOF"
    LineComment --> Done : "'\\n' or EOF"

    Slash --> BlockComment : "'*'"
    BlockComment --> BlockComment : "not '*'"
    BlockComment --> BlockStar : "'*'"
    BlockStar --> BlockStar : "'*'"
    BlockStar --> BlockComment : "not '*' and not '/'"
    BlockStar --> Done : "'/'"
    BlockComment --> Error : "EOF (unterminated)"
    BlockStar --> Error : "EOF (unterminated)"

    Slash --> EmitSlash : "other (retract)"
```

---

## 4. Lexical Error Detection

All lexical failures raise `LexicalError(message, line, column, lexeme)` defined in `compiler/errors.py`:

- **Invalid characters:** e.g., `@`, `#`, lone `!`, lone `.`.
- **Malformed numbers:** trailing dot (`12.`), leading dot (`.5`), multiple dots (`3.14.5`), or identifier suffix attached to digits (`123abc`).
- **Invalid character literals:** empty (`''`), multi-character (`'ab'`), unclosed (`'a`), unescaped newline (`'\n` literal), invalid escape (`'\q'`).
- **Unterminated strings / invalid escapes:** unclosed `"abc`, newline inside `"..."`, invalid escape (`"bad\x"`).
- **Unterminated block comments:** `/*` reaching EOF without `*/`.
