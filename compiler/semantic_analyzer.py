"""Static semantic analyzer and type checker for CHAI."""

from __future__ import annotations

from dataclasses import dataclass, field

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
    DoWhileStmt,
    Expr,
    IdentifierExpr,
    IfStmt,
    LiteralExpr,
    MethodDecl,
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
from compiler.errors import SemanticError
from compiler.symbol_table import Symbol, SymbolTable

VALUE_TYPES: frozenset[str] = frozenset({"WHOLE", "DECIMAL", "LETTER", "TEXT", "BOOLEAN"})
CHOOSE_TYPES: frozenset[str] = frozenset({"WHOLE", "LETTER", "BOOLEAN"})
NUMERIC_TYPES: frozenset[str] = frozenset({"WHOLE", "DECIMAL"})


@dataclass
class SemanticResult:
    """Outputs of semantic analysis for downstream IR/TAC and GUI phases."""

    symbol_table: SymbolTable
    expr_types: dict[int, str] = field(default_factory=dict)
    resolved_calls: dict[int, Symbol] = field(default_factory=dict)
    resolved_symbols: dict[int, Symbol] = field(default_factory=dict)


def is_assignable(target_type: str, source_type: str) -> bool:
    """Return True if source_type can be assigned to target_type (WHOLE -> DECIMAL widening only)."""
    if target_type == source_type:
        return target_type in VALUE_TYPES
    return target_type == "DECIMAL" and source_type == "WHOLE"


class SemanticAnalyzer:
    """Performs scope resolution, type checking, overload resolution, and control-flow validation."""

    def __init__(self) -> None:
        self.symbol_table = SymbolTable()
        self.result = SemanticResult(self.symbol_table)
        self._current_return_type: str | None = None
        self._current_method_name: str | None = None
        self._loop_depth = 0
        self._choose_depth = 0

    def analyze(self, program: Program) -> SemanticResult:
        """Analyze an entire Program AST and return type/symbol metadata."""
        self.symbol_table = SymbolTable()
        self.result = SemanticResult(self.symbol_table)

        # Pass 1: register all top-level METHOD signatures (enables forward calls & mutual recursion)
        for method in program.methods:
            self._register_method(method)

        # Pass 2: analyze each METHOD body
        for method in program.methods:
            self._analyze_method(method)

        # Pass 3: analyze RECIPE Main body
        self._analyze_main(program)
        return self.result

    # ------------------------------------------------------------------
    # Top-level registration and method / Main bodies
    # ------------------------------------------------------------------

    def _register_method(self, method: MethodDecl) -> None:
        if method.return_type != "VOID" and method.return_type not in VALUE_TYPES:
            raise SemanticError(
                f"Invalid return type '{method.return_type}' on method '{method.name}'",
                method.line,
                method.column,
                method.name,
            )

        seen_params: set[str] = set()
        param_types: list[str] = []
        param_names: list[str] = []
        for param in method.params:
            if param.param_type not in VALUE_TYPES:
                raise SemanticError(
                    f"Parameter '{param.name}' cannot have type '{param.param_type}'",
                    param.line,
                    param.column,
                    param.name,
                )
            if param.name in seen_params:
                raise SemanticError(
                    f"Duplicate parameter name '{param.name}' in method '{method.name}'",
                    param.line,
                    param.column,
                    param.name,
                )
            seen_params.add(param.name)
            param_types.append(param.param_type)
            param_names.append(param.name)

        sym = Symbol(
            name=method.name,
            data_type=method.return_type,
            category="method",
            line=method.line,
            column=method.column,
            scope_name="global",
            scope_level=0,
            param_types=tuple(param_types),
            param_names=tuple(param_names),
        )
        self.symbol_table.define_method(sym)

    def _analyze_method(self, method: MethodDecl) -> None:
        scope = self.symbol_table.enter_scope(f"method:{method.name}")
        prev_ret = self._current_return_type
        prev_name = self._current_method_name
        self._current_return_type = method.return_type
        self._current_method_name = method.name

        try:
            for param in method.params:
                param_sym = Symbol(
                    name=param.name,
                    data_type=param.param_type,
                    category="parameter",
                    line=param.line,
                    column=param.column,
                    scope_name=scope.name,
                    scope_level=scope.level,
                )
                self.symbol_table.define_symbol(param_sym)
                self.result.resolved_symbols[id(param)] = param_sym

            # Analyze body statements in the method scope so locals cannot redeclare parameters
            for stmt in method.body.statements:
                self._analyze_stmt(stmt)

            if method.return_type != "VOID" and not self._definitely_returns(
                method.body.statements
            ):
                raise SemanticError(
                    f"Non-VOID method '{method.name}' may exit without returning a value of type {method.return_type}",
                    method.line,
                    method.column,
                    method.name,
                )
        finally:
            self._current_return_type = prev_ret
            self._current_method_name = prev_name
            self.symbol_table.exit_scope()

    def _analyze_main(self, program: Program) -> None:
        self.symbol_table.enter_scope("main:Main")
        prev_ret = self._current_return_type
        prev_name = self._current_method_name
        self._current_return_type = "VOID"
        self._current_method_name = "Main"
        try:
            for stmt in program.main.body.statements:
                self._analyze_stmt(stmt)
        finally:
            self._current_return_type = prev_ret
            self._current_method_name = prev_name
            self.symbol_table.exit_scope()

    # ------------------------------------------------------------------
    # Statements
    # ------------------------------------------------------------------

    def _analyze_block(self, block: Block, scope_label: str | None = None) -> None:
        label = scope_label or f"block@L{block.line}"
        self.symbol_table.enter_scope(label)
        try:
            for stmt in block.statements:
                self._analyze_stmt(stmt)
        finally:
            self.symbol_table.exit_scope()

    def _analyze_stmt(self, stmt: Stmt) -> None:
        if isinstance(stmt, Block):
            self._analyze_block(stmt)
            return

        if isinstance(stmt, VarDecl):
            self._analyze_var_decl(stmt)
            return

        if isinstance(stmt, ArrayDecl):
            self._analyze_array_decl(stmt)
            return

        if isinstance(stmt, AssignStmt):
            self._analyze_assign_stmt(stmt)
            return

        if isinstance(stmt, ServeStmt):
            for arg in stmt.args:
                arg_type = self._infer_expr(arg)
                if arg_type not in VALUE_TYPES:
                    raise SemanticError(
                        f"SERVE argument cannot have type '{arg_type}'",
                        arg.line,
                        arg.column,
                    )
            return

        if isinstance(stmt, TakeStmt):
            self._check_lvalue(stmt.target)
            return

        if isinstance(stmt, IfStmt):
            cond_type = self._infer_expr(stmt.condition)
            if cond_type != "BOOLEAN":
                raise SemanticError(
                    f"IF condition must be BOOLEAN, got {cond_type}",
                    stmt.condition.line,
                    stmt.condition.column,
                )
            self._analyze_block(stmt.then_block, f"if_then@L{stmt.then_block.line}")
            if isinstance(stmt.else_branch, IfStmt):
                self._analyze_stmt(stmt.else_branch)
            elif isinstance(stmt.else_branch, Block):
                self._analyze_block(
                    stmt.else_branch, f"otherwise@L{stmt.else_branch.line}"
                )
            return

        if isinstance(stmt, ChooseStmt):
            self._analyze_choose_stmt(stmt)
            return

        if isinstance(stmt, RepeatStmt):
            self._analyze_repeat_stmt(stmt)
            return

        if isinstance(stmt, WhileStmt):
            cond_type = self._infer_expr(stmt.condition)
            if cond_type != "BOOLEAN":
                raise SemanticError(
                    f"WHILE condition must be BOOLEAN, got {cond_type}",
                    stmt.condition.line,
                    stmt.condition.column,
                )
            self._loop_depth += 1
            try:
                self._analyze_block(stmt.body, f"while@L{stmt.line}")
            finally:
                self._loop_depth -= 1
            return

        if isinstance(stmt, DoWhileStmt):
            self._loop_depth += 1
            try:
                self._analyze_block(stmt.body, f"do_while@L{stmt.line}")
            finally:
                self._loop_depth -= 1
            cond_type = self._infer_expr(stmt.condition)
            if cond_type != "BOOLEAN":
                raise SemanticError(
                    f"DO-WHILE condition must be BOOLEAN, got {cond_type}",
                    stmt.condition.line,
                    stmt.condition.column,
                )
            return

        if isinstance(stmt, ReturnStmt):
            self._analyze_return_stmt(stmt)
            return

        if isinstance(stmt, BreakStmt):
            if self._loop_depth == 0 and self._choose_depth == 0:
                raise SemanticError(
                    "'BREAK' is only allowed inside a loop or CHOOSE statement",
                    stmt.line,
                    stmt.column,
                    "BREAK",
                )
            return

        if isinstance(stmt, CallStmt):
            self._resolve_call(stmt.name, stmt.args, stmt.line, stmt.column, id(stmt))
            return

        raise SemanticError(
            f"Unsupported statement node: {type(stmt).__name__}",
            stmt.line,
            stmt.column,
        )

    def _analyze_var_decl(self, stmt: VarDecl) -> None:
        if stmt.var_type not in VALUE_TYPES:
            raise SemanticError(
                f"Variable '{stmt.name}' cannot have type '{stmt.var_type}'",
                stmt.line,
                stmt.column,
                stmt.name,
            )
        if stmt.initializer is not None:
            init_type = self._infer_expr(stmt.initializer)
            if not is_assignable(stmt.var_type, init_type):
                raise SemanticError(
                    f"Cannot initialize {stmt.var_type} variable '{stmt.name}' with {init_type}",
                    stmt.initializer.line,
                    stmt.initializer.column,
                    stmt.name,
                )
        scope = self.symbol_table.current_scope
        sym = Symbol(
            name=stmt.name,
            data_type=stmt.var_type,
            category="variable",
            line=stmt.line,
            column=stmt.column,
            scope_name=scope.name,
            scope_level=scope.level,
        )
        self.symbol_table.define_symbol(sym)
        self.result.resolved_symbols[id(stmt)] = sym

    def _analyze_array_decl(self, stmt: ArrayDecl) -> None:
        if stmt.elem_type not in VALUE_TYPES:
            raise SemanticError(
                f"Array '{stmt.name}' cannot have element type '{stmt.elem_type}'",
                stmt.line,
                stmt.column,
                stmt.name,
            )
        if stmt.size <= 0:
            raise SemanticError(
                f"Array '{stmt.name}' size must be greater than 0, got {stmt.size}",
                stmt.line,
                stmt.column,
                stmt.name,
            )
        if stmt.initializers is not None:
            if len(stmt.initializers) != stmt.size:
                raise SemanticError(
                    f"Array '{stmt.name}' declared with size {stmt.size}, "
                    f"but initialized with {len(stmt.initializers)} element(s)",
                    stmt.line,
                    stmt.column,
                    stmt.name,
                )
            for init_expr in stmt.initializers:
                init_type = self._infer_expr(init_expr)
                if not is_assignable(stmt.elem_type, init_type):
                    raise SemanticError(
                        f"Array '{stmt.name}' element type is {stmt.elem_type}, got {init_type}",
                        init_expr.line,
                        init_expr.column,
                    )

        scope = self.symbol_table.current_scope
        sym = Symbol(
            name=stmt.name,
            data_type=stmt.elem_type,
            category="array",
            line=stmt.line,
            column=stmt.column,
            scope_name=scope.name,
            scope_level=scope.level,
            array_size=stmt.size,
        )
        self.symbol_table.define_symbol(sym)
        self.result.resolved_symbols[id(stmt)] = sym

    def _check_lvalue(self, target: IdentifierExpr | ArrayAccessExpr) -> str:
        if isinstance(target, IdentifierExpr):
            sym = self.symbol_table.lookup(target.name)
            if sym is None:
                if self.symbol_table.lookup_methods(target.name):
                    raise SemanticError(
                        f"Cannot assign or read into method '{target.name}'",
                        target.line,
                        target.column,
                        target.name,
                    )
                raise SemanticError(
                    f"Undeclared variable '{target.name}'",
                    target.line,
                    target.column,
                    target.name,
                )
            if sym.category == "array":
                raise SemanticError(
                    f"Cannot use array '{target.name}' without an index",
                    target.line,
                    target.column,
                    target.name,
                )
            self.result.resolved_symbols[id(target)] = sym
            self.result.expr_types[id(target)] = sym.data_type
            return sym.data_type

        # ArrayAccessExpr
        return self._infer_array_access(target)

    def _analyze_assign_stmt(self, stmt: AssignStmt) -> None:
        target_type = self._check_lvalue(stmt.target)
        val_type = self._infer_expr(stmt.value)
        if not is_assignable(target_type, val_type):
            raise SemanticError(
                f"Cannot assign {val_type} expression to {target_type} target",
                stmt.value.line,
                stmt.value.column,
            )

    def _analyze_choose_stmt(self, stmt: ChooseStmt) -> None:
        sel_type = self._infer_expr(stmt.selector)
        if sel_type not in CHOOSE_TYPES:
            raise SemanticError(
                f"CHOOSE selector must be WHOLE, LETTER, or BOOLEAN, got {sel_type}",
                stmt.selector.line,
                stmt.selector.column,
            )

        seen_cases: set[tuple[str, object]] = set()
        self._choose_depth += 1
        try:
            for case in stmt.cases:
                case_type, case_val = self._eval_case_literal(case)
                if case_type != sel_type:
                    raise SemanticError(
                        f"CASE label type {case_type} does not match CHOOSE selector type {sel_type}",
                        case.value.line,
                        case.value.column,
                    )
                key = (case_type, case_val)
                if key in seen_cases:
                    raise SemanticError(
                        f"Duplicate CASE label {case_val!r} in CHOOSE statement",
                        case.value.line,
                        case.value.column,
                    )
                seen_cases.add(key)

                self.symbol_table.enter_scope(f"case@L{case.line}")
                try:
                    for s in case.statements:
                        self._analyze_stmt(s)
                finally:
                    self.symbol_table.exit_scope()

                if not self._case_terminates(case.statements):
                    raise SemanticError(
                        "CHOOSE CASE arm must end with BREAK or RETURN (no implicit fall-through)",
                        case.line,
                        case.column,
                    )

            if stmt.default_clause is not None:
                self.symbol_table.enter_scope(f"default@L{stmt.default_clause.line}")
                try:
                    for s in stmt.default_clause.statements:
                        self._analyze_stmt(s)
                finally:
                    self.symbol_table.exit_scope()
        finally:
            self._choose_depth -= 1

    def _eval_case_literal(self, case: CaseClause) -> tuple[str, object]:
        node = case.value
        if isinstance(node, LiteralExpr):
            return node.literal_type, node.value
        if isinstance(node, UnaryExpr) and node.operator == "-" and isinstance(
            node.operand, LiteralExpr
        ):
            if node.operand.literal_type == "WHOLE":
                return "WHOLE", -int(node.operand.value)
        raise SemanticError(
            "CASE label must be a WHOLE, -WHOLE, LETTER, or BOOLEAN constant literal",
            node.line,
            node.column,
        )

    def _analyze_repeat_stmt(self, stmt: RepeatStmt) -> None:
        self.symbol_table.enter_scope(f"repeat@L{stmt.line}")
        try:
            if stmt.init is not None:
                self._analyze_stmt(stmt.init)
            if stmt.condition is not None:
                cond_type = self._infer_expr(stmt.condition)
                if cond_type != "BOOLEAN":
                    raise SemanticError(
                        f"REPEAT condition must be BOOLEAN, got {cond_type}",
                        stmt.condition.line,
                        stmt.condition.column,
                    )
            if stmt.update is not None:
                self._analyze_stmt(stmt.update)

            self._loop_depth += 1
            try:
                for body_stmt in stmt.body.statements:
                    self._analyze_stmt(body_stmt)
            finally:
                self._loop_depth -= 1
        finally:
            self.symbol_table.exit_scope()

    def _analyze_return_stmt(self, stmt: ReturnStmt) -> None:
        assert self._current_return_type is not None
        expected = self._current_return_type
        if expected == "VOID":
            if stmt.value is not None:
                raise SemanticError(
                    f"VOID context '{self._current_method_name}' cannot return a value",
                    stmt.value.line,
                    stmt.value.column,
                )
            return

        if stmt.value is None:
            raise SemanticError(
                f"Non-VOID method '{self._current_method_name}' must return a {expected} value",
                stmt.line,
                stmt.column,
            )
        actual = self._infer_expr(stmt.value)
        if not is_assignable(expected, actual):
            raise SemanticError(
                f"Cannot return {actual} from method '{self._current_method_name}' expecting {expected}",
                stmt.value.line,
                stmt.value.column,
            )

    # ------------------------------------------------------------------
    # Control-flow termination helpers
    # ------------------------------------------------------------------

    def _definitely_returns(self, stmts: list[Stmt]) -> bool:
        for stmt in stmts:
            if isinstance(stmt, ReturnStmt):
                return True
            if isinstance(stmt, Block):
                if self._definitely_returns(stmt.statements):
                    return True
            elif isinstance(stmt, IfStmt):
                if stmt.else_branch is not None:
                    then_ret = self._definitely_returns(stmt.then_block.statements)
                    else_ret = (
                        self._definitely_returns([stmt.else_branch])
                        if isinstance(stmt.else_branch, IfStmt)
                        else self._definitely_returns(stmt.else_branch.statements)
                    )
                    if then_ret and else_ret:
                        return True
            elif isinstance(stmt, ChooseStmt):
                if stmt.default_clause is not None and stmt.cases:
                    cases_ret = all(
                        self._definitely_returns(c.statements) for c in stmt.cases
                    )
                    def_ret = self._definitely_returns(stmt.default_clause.statements)
                    if cases_ret and def_ret:
                        return True
        return False

    def _case_terminates(self, stmts: list[Stmt]) -> bool:
        for stmt in stmts:
            if isinstance(stmt, (BreakStmt, ReturnStmt)):
                return True
            if isinstance(stmt, Block) and self._case_terminates(stmt.statements):
                return True
            if isinstance(stmt, IfStmt) and stmt.else_branch is not None:
                then_ok = self._case_terminates(stmt.then_block.statements)
                else_ok = (
                    self._case_terminates([stmt.else_branch])
                    if isinstance(stmt.else_branch, IfStmt)
                    else self._case_terminates(stmt.else_branch.statements)
                )
                if then_ok and else_ok:
                    return True
        return False

    # ------------------------------------------------------------------
    # Expressions & Method Overload Resolution
    # ------------------------------------------------------------------

    def _infer_expr(self, expr: Expr) -> str:
        inferred = self._compute_expr_type(expr)
        self.result.expr_types[id(expr)] = inferred
        return inferred

    def _compute_expr_type(self, expr: Expr) -> str:
        if isinstance(expr, LiteralExpr):
            return expr.literal_type

        if isinstance(expr, IdentifierExpr):
            sym = self.symbol_table.lookup(expr.name)
            if sym is None:
                if self.symbol_table.lookup_methods(expr.name):
                    raise SemanticError(
                        f"Method '{expr.name}' cannot be used as a value without calling it",
                        expr.line,
                        expr.column,
                        expr.name,
                    )
                raise SemanticError(
                    f"Undeclared identifier '{expr.name}'",
                    expr.line,
                    expr.column,
                    expr.name,
                )
            if sym.category == "array":
                raise SemanticError(
                    f"Array '{expr.name}' cannot be used as a scalar value without indexing",
                    expr.line,
                    expr.column,
                    expr.name,
                )
            self.result.resolved_symbols[id(expr)] = sym
            return sym.data_type

        if isinstance(expr, ArrayAccessExpr):
            return self._infer_array_access(expr)

        if isinstance(expr, CallExpr):
            sym = self._resolve_call(
                expr.name, expr.args, expr.line, expr.column, id(expr)
            )
            if sym.data_type == "VOID":
                raise SemanticError(
                    f"VOID method '{expr.name}' cannot be used inside an expression",
                    expr.line,
                    expr.column,
                    expr.name,
                )
            return sym.data_type

        if isinstance(expr, UnaryExpr):
            op_type = self._infer_expr(expr.operand)
            if expr.operator == "NOT":
                if op_type != "BOOLEAN":
                    raise SemanticError(
                        f"Logical 'NOT' requires BOOLEAN operand, got {op_type}",
                        expr.line,
                        expr.column,
                    )
                return "BOOLEAN"
            if expr.operator in ("+", "-"):
                if op_type not in NUMERIC_TYPES:
                    raise SemanticError(
                        f"Unary '{expr.operator}' requires WHOLE or DECIMAL operand, got {op_type}",
                        expr.line,
                        expr.column,
                    )
                return op_type
            raise SemanticError(
                f"Unknown unary operator '{expr.operator}'", expr.line, expr.column
            )

        if isinstance(expr, BinaryExpr):
            return self._infer_binary_expr(expr)

        raise SemanticError(
            f"Unsupported expression node: {type(expr).__name__}", expr.line, expr.column
        )

    def _infer_array_access(self, expr: ArrayAccessExpr) -> str:
        sym = self.symbol_table.lookup(expr.name)
        if sym is None:
            raise SemanticError(
                f"Undeclared array '{expr.name}'",
                expr.line,
                expr.column,
                expr.name,
            )
        if sym.category != "array":
            raise SemanticError(
                f"'{expr.name}' is not an array and cannot be indexed",
                expr.line,
                expr.column,
                expr.name,
            )
        idx_type = self._infer_expr(expr.index)
        if idx_type != "WHOLE":
            raise SemanticError(
                f"Array index for '{expr.name}' must be WHOLE, got {idx_type}",
                expr.index.line,
                expr.index.column,
            )
        self.result.resolved_symbols[id(expr)] = sym
        self.result.expr_types[id(expr)] = sym.data_type
        return sym.data_type

    def _infer_binary_expr(self, expr: BinaryExpr) -> str:
        left_type = self._infer_expr(expr.left)
        right_type = self._infer_expr(expr.right)
        op = expr.operator

        if op in ("AND", "OR"):
            if left_type != "BOOLEAN" or right_type != "BOOLEAN":
                raise SemanticError(
                    f"Logical '{op}' requires BOOLEAN operands, got {left_type} and {right_type}",
                    expr.line,
                    expr.column,
                )
            return "BOOLEAN"

        if op in ("==", "!="):
            if left_type == right_type and left_type in VALUE_TYPES:
                return "BOOLEAN"
            if left_type in NUMERIC_TYPES and right_type in NUMERIC_TYPES:
                return "BOOLEAN"
            raise SemanticError(
                f"Cannot compare {left_type} and {right_type} with '{op}'",
                expr.line,
                expr.column,
            )

        if op in ("<", "<=", ">", ">="):
            if left_type in NUMERIC_TYPES and right_type in NUMERIC_TYPES:
                return "BOOLEAN"
            raise SemanticError(
                f"Relational operator '{op}' requires numeric operands, got {left_type} and {right_type}",
                expr.line,
                expr.column,
            )

        if op == "+":
            if left_type == "TEXT" and right_type == "TEXT":
                return "TEXT"
            if left_type in NUMERIC_TYPES and right_type in NUMERIC_TYPES:
                return "DECIMAL" if "DECIMAL" in (left_type, right_type) else "WHOLE"
            raise SemanticError(
                f"Operator '+' does not support operands {left_type} and {right_type}",
                expr.line,
                expr.column,
            )

        if op in ("-", "*", "/"):
            if left_type in NUMERIC_TYPES and right_type in NUMERIC_TYPES:
                return "DECIMAL" if "DECIMAL" in (left_type, right_type) else "WHOLE"
            raise SemanticError(
                f"Arithmetic operator '{op}' requires numeric operands, got {left_type} and {right_type}",
                expr.line,
                expr.column,
            )

        if op == "%":
            if left_type == "WHOLE" and right_type == "WHOLE":
                return "WHOLE"
            raise SemanticError(
                f"Modulo operator '%' requires WHOLE operands, got {left_type} and {right_type}",
                expr.line,
                expr.column,
            )

        raise SemanticError(f"Unknown binary operator '{op}'", expr.line, expr.column)

    def _resolve_call(
        self,
        name: str,
        args: list[Expr],
        line: int,
        column: int,
        node_id: int,
    ) -> Symbol:
        overloads = self.symbol_table.lookup_methods(name)
        if not overloads:
            raise SemanticError(
                f"Call to undeclared method '{name}'", line, column, name
            )

        arg_types = [self._infer_expr(arg) for arg in args]

        # Score matching overloads: 0 per exact match, 1 per WHOLE -> DECIMAL widening
        candidates: list[tuple[int, Symbol]] = []
        for sym in overloads:
            if len(sym.param_types) != len(arg_types):
                continue
            cost = 0
            ok = True
            for p_type, a_type in zip(sym.param_types, arg_types):
                if p_type == a_type:
                    continue
                if p_type == "DECIMAL" and a_type == "WHOLE":
                    cost += 1
                else:
                    ok = False
                    break
            if ok:
                candidates.append((cost, sym))

        if not candidates:
            sig_list = "; ".join(s.signature_str() for s in overloads)
            raise SemanticError(
                f"No overload of method '{name}' matches argument types ({', '.join(arg_types)}). "
                f"Available: {sig_list}",
                line,
                column,
                name,
            )

        best_cost = min(c for c, _ in candidates)
        best = [sym for c, sym in candidates if c == best_cost]
        if len(best) > 1:
            tied = "; ".join(s.signature_str() for s in best)
            raise SemanticError(
                f"Ambiguous call to overloaded method '{name}({', '.join(arg_types)})': {tied}",
                line,
                column,
                name,
            )

        chosen = best[0]
        self.result.resolved_calls[node_id] = chosen
        return chosen
