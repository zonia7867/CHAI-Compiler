"""Handwritten LL(1) recursive-descent parser for CHAI."""

from __future__ import annotations

from compiler.ast_nodes import (
    ArrayAccessExpr,
    ArrayDecl,
    AssignStmt,
    BinaryExpr,
    Block,
    BreakStmt,
    CallExpr,
    CallStmt,
    CaseClause,
    ChooseStmt,
    DefaultClause,
    DoWhileStmt,
    Expr,
    IdentifierExpr,
    IfStmt,
    LiteralExpr,
    MainRecipe,
    MethodDecl,
    Param,
    Program,
    RepeatStmt,
    ReturnStmt,
    ServeStmt,
    Stmt,
    TakeStmt,
    UnaryExpr,
    VarDecl,
    WhileStmt,
)
from compiler.errors import ParseError
from compiler.tokens import Token, TokenType

VALUE_TYPE_TOKENS: dict[TokenType, str] = {
    TokenType.WHOLE: "WHOLE",
    TokenType.DECIMAL: "DECIMAL",
    TokenType.LETTER: "LETTER",
    TokenType.TEXT: "TEXT",
    TokenType.BOOLEAN: "BOOLEAN",
}

STMT_START_TOKENS: frozenset[TokenType] = frozenset(
    {
        TokenType.INGREDIENT,
        TokenType.SET,
        TokenType.SERVE,
        TokenType.TAKE,
        TokenType.IF,
        TokenType.CHOOSE,
        TokenType.REPEAT,
        TokenType.WHILE,
        TokenType.DO,
        TokenType.RETURN,
        TokenType.BREAK,
        TokenType.LBRACE,
        TokenType.IDENTIFIER,
    }
)


class Parser:
    """Recursive-descent parser following the Phase 1 CHAI LL(1) grammar."""

    def __init__(self, tokens: list[Token]) -> None:
        if not tokens:
            raise ValueError("Token list must contain at least an EOF token.")
        self.tokens = tokens
        self.pos = 0
        self.errors: list[ParseError] = []

    # ------------------------------------------------------------------
    # Token stream helpers
    # ------------------------------------------------------------------

    def _current(self) -> Token:
        return self.tokens[self.pos]

    def _previous(self) -> Token:
        return self.tokens[self.pos - 1]

    def _is_at_end(self) -> bool:
        return self._current().token_type == TokenType.EOF

    def _check(self, token_type: TokenType) -> bool:
        return self._current().token_type == token_type

    def _check_any(self, *token_types: TokenType) -> bool:
        return self._current().token_type in token_types

    def _advance(self) -> Token:
        tok = self._current()
        if not self._is_at_end():
            self.pos += 1
        return tok

    def _match(self, *token_types: TokenType) -> bool:
        if self._current().token_type in token_types:
            self._advance()
            return True
        return False

    def _expect(self, token_type: TokenType, message: str) -> Token:
        if self._check(token_type):
            return self._advance()
        tok = self._current()
        raise ParseError(
            f"{message} (found {tok.token_type.name} {tok.lexeme!r})",
            tok.line,
            tok.column,
            tok.lexeme,
        )

    def _error_at_current(self, message: str) -> ParseError:
        tok = self._current()
        return ParseError(
            f"{message} (found {tok.token_type.name} {tok.lexeme!r})",
            tok.line,
            tok.column,
            tok.lexeme,
        )

    def _synchronize_statement(self) -> None:
        """Advance to the next statement boundary after a syntax error."""
        if not self._is_at_end():
            self._advance()
        while not self._is_at_end():
            if self._previous().token_type == TokenType.SEMICOLON:
                return
            if self._check_any(
                TokenType.RBRACE,
                TokenType.CASE,
                TokenType.DEFAULT,
                TokenType.METHOD,
                TokenType.RECIPE,
            ):
                return
            if self._current().token_type in STMT_START_TOKENS:
                return
            self._advance()

    def _synchronize_top_level(self) -> None:
        """Advance to the next top-level METHOD or RECIPE declaration."""
        if not self._is_at_end():
            self._advance()
        while not self._is_at_end():
            if self._check_any(TokenType.METHOD, TokenType.RECIPE):
                return
            self._advance()

    # ------------------------------------------------------------------
    # Public entry points
    # ------------------------------------------------------------------

    def parse(self) -> Program:
        """Parse the token stream into a Program AST, raising ParseError on syntax errors."""
        program, errors = self.parse_with_recovery()
        if errors:
            raise errors[0]
        assert program is not None
        return program

    def parse_with_recovery(self) -> tuple[Program | None, list[ParseError]]:
        """Parse the token stream, collecting syntax errors with panic-mode recovery."""
        self.errors = []
        methods: list[MethodDecl] = []
        main_recipe: MainRecipe | None = None
        start_tok = self._current()

        while self._check(TokenType.METHOD):
            try:
                methods.append(self._parse_method_decl())
            except ParseError as err:
                self.errors.append(err)
                self._synchronize_top_level()

        if self._check(TokenType.RECIPE):
            try:
                main_recipe = self._parse_main_recipe()
            except ParseError as err:
                self.errors.append(err)
                self._synchronize_top_level()
        else:
            self.errors.append(
                self._error_at_current("Expected mandatory 'RECIPE Main' entry point")
            )

        while not self._is_at_end():
            if self._check(TokenType.METHOD):
                try:
                    methods.append(self._parse_method_decl())
                except ParseError as err:
                    self.errors.append(err)
                    self._synchronize_top_level()
            elif self._check(TokenType.RECIPE):
                err = self._error_at_current(
                    "Only one 'RECIPE Main' entry point is allowed per program"
                )
                self.errors.append(err)
                self._synchronize_top_level()
            else:
                err = self._error_at_current(
                    "Expected top-level 'METHOD' or 'RECIPE Main' declaration"
                )
                self.errors.append(err)
                self._synchronize_top_level()

        if self.errors or main_recipe is None:
            return None, self.errors
        return Program(start_tok.line, start_tok.column, methods, main_recipe), []

    # ------------------------------------------------------------------
    # Top-level declarations
    # ------------------------------------------------------------------

    def _parse_method_decl(self) -> MethodDecl:
        kw = self._expect(TokenType.METHOD, "Expected 'METHOD'")
        ret_type = self._parse_return_type()
        name_tok = self._expect(TokenType.IDENTIFIER, "Expected method name")
        self._expect(TokenType.LPAREN, "Expected '(' after method name")
        params = self._parse_param_list_opt()
        self._expect(TokenType.RPAREN, "Expected ')' after method parameters")
        body = self._parse_block()
        return MethodDecl(kw.line, kw.column, ret_type, name_tok.lexeme, params, body)

    def _parse_main_recipe(self) -> MainRecipe:
        kw = self._expect(TokenType.RECIPE, "Expected 'RECIPE'")
        name_tok = self._expect(TokenType.IDENTIFIER, "Expected 'Main' after 'RECIPE'")
        if name_tok.lexeme != "Main":
            raise ParseError(
                f"Entry point recipe must be named 'Main', got {name_tok.lexeme!r}",
                name_tok.line,
                name_tok.column,
                name_tok.lexeme,
            )
        body = self._parse_block()
        return MainRecipe(kw.line, kw.column, name_tok.lexeme, body)

    def _parse_return_type(self) -> str:
        if self._match(TokenType.VOID):
            return "VOID"
        return self._parse_type()

    def _parse_type(self) -> str:
        tok = self._current()
        if tok.token_type in VALUE_TYPE_TOKENS:
            self._advance()
            return VALUE_TYPE_TOKENS[tok.token_type]
        raise self._error_at_current(
            "Expected data type (WHOLE, DECIMAL, LETTER, TEXT, or BOOLEAN)"
        )

    def _parse_param_list_opt(self) -> list[Param]:
        if self._current().token_type not in VALUE_TYPE_TOKENS:
            return []
        params = [self._parse_param()]
        while self._match(TokenType.COMMA):
            params.append(self._parse_param())
        return params

    def _parse_param(self) -> Param:
        tok = self._current()
        param_type = self._parse_type()
        name_tok = self._expect(TokenType.IDENTIFIER, "Expected parameter name")
        return Param(tok.line, tok.column, param_type, name_tok.lexeme)

    # ------------------------------------------------------------------
    # Blocks and statements
    # ------------------------------------------------------------------

    def _parse_block(self) -> Block:
        lbrace = self._expect(TokenType.LBRACE, "Expected '{'")
        stmts = self._parse_stmt_list(stop_tokens=(TokenType.RBRACE,))
        self._expect(TokenType.RBRACE, "Expected '}'")
        return Block(lbrace.line, lbrace.column, stmts)

    def _parse_stmt_list(self, stop_tokens: tuple[TokenType, ...]) -> list[Stmt]:
        stmts: list[Stmt] = []
        while not self._is_at_end() and self._current().token_type not in stop_tokens:
            try:
                stmts.append(self._parse_stmt())
            except ParseError as err:
                self.errors.append(err)
                self._synchronize_statement()
        return stmts

    def _parse_stmt(self) -> Stmt:
        tt = self._current().token_type
        if tt == TokenType.INGREDIENT:
            return self._parse_var_decl()
        if tt == TokenType.SET:
            return self._parse_assign_stmt()
        if tt == TokenType.SERVE:
            return self._parse_serve_stmt()
        if tt == TokenType.TAKE:
            return self._parse_take_stmt()
        if tt == TokenType.IF:
            return self._parse_if_stmt()
        if tt == TokenType.CHOOSE:
            return self._parse_choose_stmt()
        if tt == TokenType.REPEAT:
            return self._parse_repeat_stmt()
        if tt == TokenType.WHILE:
            return self._parse_while_stmt()
        if tt == TokenType.DO:
            return self._parse_do_while_stmt()
        if tt == TokenType.RETURN:
            return self._parse_return_stmt()
        if tt == TokenType.BREAK:
            return self._parse_break_stmt()
        if tt == TokenType.LBRACE:
            return self._parse_block()
        if tt == TokenType.IDENTIFIER:
            return self._parse_call_stmt()
        raise self._error_at_current("Expected statement")

    def _parse_var_decl(self) -> VarDecl | ArrayDecl:
        kw = self._expect(TokenType.INGREDIENT, "Expected 'INGREDIENT'")
        var_type = self._parse_type()
        name_tok = self._expect(TokenType.IDENTIFIER, "Expected variable name")

        if self._match(TokenType.LBRACKET):
            size_tok = self._expect(TokenType.WHOLE_LIT, "Expected array size literal")
            self._expect(TokenType.RBRACKET, "Expected ']' after array size")
            initializers: list[Expr] | None = None
            if self._match(TokenType.ASSIGN):
                self._expect(TokenType.LBRACE, "Expected '{' for array initializer")
                initializers = self._parse_expr_list()
                self._expect(TokenType.RBRACE, "Expected '}' after array initializer")
            self._expect(TokenType.SEMICOLON, "Expected ';' after array declaration")
            return ArrayDecl(
                kw.line,
                kw.column,
                var_type,
                name_tok.lexeme,
                int(size_tok.literal),  # type: ignore[arg-type]
                initializers,
            )

        initializer: Expr | None = None
        if self._match(TokenType.ASSIGN):
            initializer = self._parse_expr()
        self._expect(TokenType.SEMICOLON, "Expected ';' after variable declaration")
        return VarDecl(kw.line, kw.column, var_type, name_tok.lexeme, initializer)

    def _parse_assign_stmt(self) -> AssignStmt:
        kw = self._expect(TokenType.SET, "Expected 'SET'")
        target = self._parse_lvalue()
        self._expect(TokenType.ASSIGN, "Expected '=' in assignment")
        value = self._parse_expr()
        self._expect(TokenType.SEMICOLON, "Expected ';' after assignment")
        return AssignStmt(kw.line, kw.column, target, value)

    def _parse_lvalue(self) -> IdentifierExpr | ArrayAccessExpr:
        name_tok = self._expect(TokenType.IDENTIFIER, "Expected identifier")
        if self._match(TokenType.LBRACKET):
            index = self._parse_expr()
            self._expect(TokenType.RBRACKET, "Expected ']' after array index")
            return ArrayAccessExpr(name_tok.line, name_tok.column, name_tok.lexeme, index)
        return IdentifierExpr(name_tok.line, name_tok.column, name_tok.lexeme)

    def _parse_serve_stmt(self) -> ServeStmt:
        kw = self._expect(TokenType.SERVE, "Expected 'SERVE'")
        self._expect(TokenType.LPAREN, "Expected '(' after 'SERVE'")
        args = self._parse_arg_list_opt()
        self._expect(TokenType.RPAREN, "Expected ')' after SERVE arguments")
        self._expect(TokenType.SEMICOLON, "Expected ';' after SERVE statement")
        return ServeStmt(kw.line, kw.column, args)

    def _parse_take_stmt(self) -> TakeStmt:
        kw = self._expect(TokenType.TAKE, "Expected 'TAKE'")
        self._expect(TokenType.LPAREN, "Expected '(' after 'TAKE'")
        target = self._parse_lvalue()
        self._expect(TokenType.RPAREN, "Expected ')' after TAKE target")
        self._expect(TokenType.SEMICOLON, "Expected ';' after TAKE statement")
        return TakeStmt(kw.line, kw.column, target)

    def _parse_if_stmt(self) -> IfStmt:
        kw = self._expect(TokenType.IF, "Expected 'IF'")
        self._expect(TokenType.LPAREN, "Expected '(' after 'IF'")
        condition = self._parse_expr()
        self._expect(TokenType.RPAREN, "Expected ')' after IF condition")
        then_block = self._parse_block()

        else_branch: Block | IfStmt | None = None
        if self._match(TokenType.OTHERWISE):
            if self._check(TokenType.IF):
                else_branch = self._parse_if_stmt()
            else:
                else_branch = self._parse_block()
        return IfStmt(kw.line, kw.column, condition, then_block, else_branch)

    def _parse_choose_stmt(self) -> ChooseStmt:
        kw = self._expect(TokenType.CHOOSE, "Expected 'CHOOSE'")
        self._expect(TokenType.LPAREN, "Expected '(' after 'CHOOSE'")
        selector = self._parse_expr()
        self._expect(TokenType.RPAREN, "Expected ')' after CHOOSE selector")
        self._expect(TokenType.LBRACE, "Expected '{' to open CHOOSE body")

        cases: list[CaseClause] = []
        while self._check(TokenType.CASE):
            cases.append(self._parse_case_clause())

        default_clause: DefaultClause | None = None
        if self._check(TokenType.DEFAULT):
            def_kw = self._advance()
            self._expect(TokenType.COLON, "Expected ':' after 'DEFAULT'")
            def_stmts = self._parse_stmt_list(stop_tokens=(TokenType.RBRACE,))
            default_clause = DefaultClause(def_kw.line, def_kw.column, def_stmts)

        self._expect(TokenType.RBRACE, "Expected '}' to close CHOOSE body")
        return ChooseStmt(kw.line, kw.column, selector, cases, default_clause)

    def _parse_case_clause(self) -> CaseClause:
        kw = self._expect(TokenType.CASE, "Expected 'CASE'")
        value = self._parse_case_literal()
        self._expect(TokenType.COLON, "Expected ':' after CASE literal")
        stmts = self._parse_stmt_list(
            stop_tokens=(TokenType.CASE, TokenType.DEFAULT, TokenType.RBRACE)
        )
        return CaseClause(kw.line, kw.column, value, stmts)

    def _parse_case_literal(self) -> LiteralExpr | UnaryExpr:
        tok = self._current()
        if self._match(TokenType.WHOLE_LIT):
            return LiteralExpr(tok.line, tok.column, int(tok.literal), "WHOLE")  # type: ignore[arg-type]
        if self._match(TokenType.MINUS):
            num_tok = self._expect(TokenType.WHOLE_LIT, "Expected integer literal after '-' in CASE")
            lit = LiteralExpr(num_tok.line, num_tok.column, int(num_tok.literal), "WHOLE")  # type: ignore[arg-type]
            return UnaryExpr(tok.line, tok.column, "-", lit)
        if self._match(TokenType.LETTER_LIT):
            return LiteralExpr(tok.line, tok.column, str(tok.literal), "LETTER")
        if self._match(TokenType.TRUE):
            return LiteralExpr(tok.line, tok.column, True, "BOOLEAN")
        if self._match(TokenType.FALSE):
            return LiteralExpr(tok.line, tok.column, False, "BOOLEAN")
        raise self._error_at_current(
            "Expected case literal (WHOLE, -WHOLE, LETTER, TRUE, or FALSE)"
        )

    def _parse_repeat_stmt(self) -> RepeatStmt:
        kw = self._expect(TokenType.REPEAT, "Expected 'REPEAT'")
        self._expect(TokenType.LPAREN, "Expected '(' after 'REPEAT'")

        init: VarDecl | AssignStmt | None = None
        if self._check(TokenType.INGREDIENT):
            init_kw = self._advance()
            var_type = self._parse_type()
            name_tok = self._expect(TokenType.IDENTIFIER, "Expected loop variable name")
            self._expect(TokenType.ASSIGN, "Expected '=' in REPEAT initializer")
            val = self._parse_expr()
            init = VarDecl(init_kw.line, init_kw.column, var_type, name_tok.lexeme, val)
        elif self._check(TokenType.SET):
            set_kw = self._advance()
            target = self._parse_lvalue()
            self._expect(TokenType.ASSIGN, "Expected '=' in REPEAT initializer")
            val = self._parse_expr()
            init = AssignStmt(set_kw.line, set_kw.column, target, val)

        self._expect(TokenType.SEMICOLON, "Expected ';' after REPEAT initializer")

        condition: Expr | None = None
        if not self._check(TokenType.SEMICOLON):
            condition = self._parse_expr()
        self._expect(TokenType.SEMICOLON, "Expected ';' after REPEAT condition")

        update: AssignStmt | None = None
        if self._check(TokenType.SET):
            set_kw = self._advance()
            target = self._parse_lvalue()
            self._expect(TokenType.ASSIGN, "Expected '=' in REPEAT update")
            val = self._parse_expr()
            update = AssignStmt(set_kw.line, set_kw.column, target, val)

        self._expect(TokenType.RPAREN, "Expected ')' after REPEAT header")
        body = self._parse_block()
        return RepeatStmt(kw.line, kw.column, init, condition, update, body)

    def _parse_while_stmt(self) -> WhileStmt:
        kw = self._expect(TokenType.WHILE, "Expected 'WHILE'")
        self._expect(TokenType.LPAREN, "Expected '(' after 'WHILE'")
        condition = self._parse_expr()
        self._expect(TokenType.RPAREN, "Expected ')' after WHILE condition")
        body = self._parse_block()
        return WhileStmt(kw.line, kw.column, condition, body)

    def _parse_do_while_stmt(self) -> DoWhileStmt:
        kw = self._expect(TokenType.DO, "Expected 'DO'")
        body = self._parse_block()
        self._expect(TokenType.WHILE, "Expected 'WHILE' after DO block")
        self._expect(TokenType.LPAREN, "Expected '(' after 'WHILE'")
        condition = self._parse_expr()
        self._expect(TokenType.RPAREN, "Expected ')' after DO-WHILE condition")
        self._expect(TokenType.SEMICOLON, "Expected ';' after DO-WHILE statement")
        return DoWhileStmt(kw.line, kw.column, body, condition)

    def _parse_return_stmt(self) -> ReturnStmt:
        kw = self._expect(TokenType.RETURN, "Expected 'RETURN'")
        value: Expr | None = None
        if not self._check(TokenType.SEMICOLON):
            value = self._parse_expr()
        self._expect(TokenType.SEMICOLON, "Expected ';' after RETURN statement")
        return ReturnStmt(kw.line, kw.column, value)

    def _parse_break_stmt(self) -> BreakStmt:
        kw = self._expect(TokenType.BREAK, "Expected 'BREAK'")
        self._expect(TokenType.SEMICOLON, "Expected ';' after 'BREAK'")
        return BreakStmt(kw.line, kw.column)

    def _parse_call_stmt(self) -> CallStmt:
        name_tok = self._expect(TokenType.IDENTIFIER, "Expected method name")
        self._expect(TokenType.LPAREN, "Expected '(' in method call statement")
        args = self._parse_arg_list_opt()
        self._expect(TokenType.RPAREN, "Expected ')' after method arguments")
        self._expect(TokenType.SEMICOLON, "Expected ';' after method call")
        return CallStmt(name_tok.line, name_tok.column, name_tok.lexeme, args)

    def _parse_arg_list_opt(self) -> list[Expr]:
        if self._check(TokenType.RPAREN):
            return []
        return self._parse_expr_list()

    def _parse_expr_list(self) -> list[Expr]:
        exprs = [self._parse_expr()]
        while self._match(TokenType.COMMA):
            exprs.append(self._parse_expr())
        return exprs

    # ------------------------------------------------------------------
    # Expressions (9 precedence levels, left-associative binary ops)
    # ------------------------------------------------------------------

    def _parse_expr(self) -> Expr:
        return self._parse_or_expr()

    def _parse_or_expr(self) -> Expr:
        expr = self._parse_and_expr()
        while self._match(TokenType.OR):
            op = self._previous()
            right = self._parse_and_expr()
            expr = BinaryExpr(op.line, op.column, expr, "OR", right)
        return expr

    def _parse_and_expr(self) -> Expr:
        expr = self._parse_not_expr()
        while self._match(TokenType.AND):
            op = self._previous()
            right = self._parse_not_expr()
            expr = BinaryExpr(op.line, op.column, expr, "AND", right)
        return expr

    def _parse_not_expr(self) -> Expr:
        if self._match(TokenType.NOT):
            op = self._previous()
            operand = self._parse_not_expr()
            return UnaryExpr(op.line, op.column, "NOT", operand)
        return self._parse_eq_expr()

    def _parse_eq_expr(self) -> Expr:
        expr = self._parse_rel_expr()
        while self._match(TokenType.EQ, TokenType.NEQ):
            op = self._previous()
            right = self._parse_rel_expr()
            expr = BinaryExpr(op.line, op.column, expr, op.lexeme, right)
        return expr

    def _parse_rel_expr(self) -> Expr:
        expr = self._parse_add_expr()
        while self._match(TokenType.LT, TokenType.LTE, TokenType.GT, TokenType.GTE):
            op = self._previous()
            right = self._parse_add_expr()
            expr = BinaryExpr(op.line, op.column, expr, op.lexeme, right)
        return expr

    def _parse_add_expr(self) -> Expr:
        expr = self._parse_mul_expr()
        while self._match(TokenType.PLUS, TokenType.MINUS):
            op = self._previous()
            right = self._parse_mul_expr()
            expr = BinaryExpr(op.line, op.column, expr, op.lexeme, right)
        return expr

    def _parse_mul_expr(self) -> Expr:
        expr = self._parse_unary_expr()
        while self._match(TokenType.STAR, TokenType.SLASH, TokenType.PERCENT):
            op = self._previous()
            right = self._parse_unary_expr()
            expr = BinaryExpr(op.line, op.column, expr, op.lexeme, right)
        return expr

    def _parse_unary_expr(self) -> Expr:
        if self._match(TokenType.MINUS, TokenType.PLUS):
            op = self._previous()
            operand = self._parse_unary_expr()
            return UnaryExpr(op.line, op.column, op.lexeme, operand)
        return self._parse_primary()

    def _parse_primary(self) -> Expr:
        tok = self._current()

        if self._match(TokenType.IDENTIFIER):
            if self._match(TokenType.LPAREN):
                args = self._parse_arg_list_opt()
                self._expect(TokenType.RPAREN, "Expected ')' after call arguments")
                return CallExpr(tok.line, tok.column, tok.lexeme, args)
            if self._match(TokenType.LBRACKET):
                index = self._parse_expr()
                self._expect(TokenType.RBRACKET, "Expected ']' after array index")
                return ArrayAccessExpr(tok.line, tok.column, tok.lexeme, index)
            return IdentifierExpr(tok.line, tok.column, tok.lexeme)

        if self._match(TokenType.WHOLE_LIT):
            return LiteralExpr(tok.line, tok.column, int(tok.literal), "WHOLE")  # type: ignore[arg-type]
        if self._match(TokenType.DECIMAL_LIT):
            return LiteralExpr(tok.line, tok.column, float(tok.literal), "DECIMAL")  # type: ignore[arg-type]
        if self._match(TokenType.LETTER_LIT):
            return LiteralExpr(tok.line, tok.column, str(tok.literal), "LETTER")
        if self._match(TokenType.TEXT_LIT):
            return LiteralExpr(tok.line, tok.column, str(tok.literal), "TEXT")
        if self._match(TokenType.TRUE):
            return LiteralExpr(tok.line, tok.column, True, "BOOLEAN")
        if self._match(TokenType.FALSE):
            return LiteralExpr(tok.line, tok.column, False, "BOOLEAN")

        if self._match(TokenType.LPAREN):
            inner = self._parse_expr()
            self._expect(TokenType.RPAREN, "Expected ')' after expression")
            return inner

        raise self._error_at_current("Expected expression")
