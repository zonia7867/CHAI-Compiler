"""Three-Address Code (TAC) representation and AST-to-TAC generator for CHAI."""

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
from compiler.semantic_analyzer import SemanticAnalyzer, SemanticResult
from compiler.symbol_table import Symbol

DEFAULT_VALUES: dict[str, object] = {
    "WHOLE": 0,
    "DECIMAL": 0.0,
    "LETTER": "\0",
    "TEXT": "",
    "BOOLEAN": False,
}


@dataclass
class TACInstruction:
    """Single Three-Address Code instruction."""

    op: str
    arg1: object = None
    arg2: object = None
    result: str | None = None

    def format(self) -> str:
        if self.op == "LABEL":
            return f"LABEL {self.arg1}:"
        if self.op == "FUNC_BEGIN":
            return f"FUNC_BEGIN {self.arg1}"
        if self.op == "FUNC_END":
            return f"FUNC_END {self.arg1}"
        if self.op == "PARAM_DEF":
            return f"  PARAM_DEF {self.arg1}"
        if self.op == "GOTO":
            return f"  GOTO {self.arg1}"
        if self.op in ("IF_FALSE", "IF_TRUE"):
            return f"  {self.op} {self.arg1} GOTO {self.arg2}"
        if self.op == "ASSIGN":
            return f"  {self.result} = {_fmt_val(self.arg1)}"
        if self.op == "WIDEN":
            return f"  {self.result} = WIDEN {_fmt_val(self.arg1)}"
        if self.op in ("UNARY -", "UNARY +", "NOT"):
            op_sym = "NOT " if self.op == "NOT" else self.op.split()[-1]
            return f"  {self.result} = {op_sym}{_fmt_val(self.arg1)}"
        if self.op == "ALLOC_ARR":
            return f"  ALLOC_ARR {self.result}[{self.arg1}] : {self.arg2}"
        if self.op == "ARRAY_LOAD":
            return f"  {self.result} = {self.arg1}[{_fmt_val(self.arg2)}]"
        if self.op == "ARRAY_STORE":
            return f"  {self.result}[{_fmt_val(self.arg1)}] = {_fmt_val(self.arg2)}"
        if self.op == "PARAM":
            return f"  PARAM {_fmt_val(self.arg1)}"
        if self.op == "CALL":
            if self.result is not None:
                return f"  {self.result} = CALL {self.arg1}, {self.arg2}"
            return f"  CALL {self.arg1}, {self.arg2}"
        if self.op == "RETURN":
            if self.arg1 is not None:
                return f"  RETURN {_fmt_val(self.arg1)}"
            return "  RETURN"
        if self.op == "READ":
            return f"  READ {self.result} : {self.arg1}"
        if self.op == "WRITE":
            return f"  WRITE {_fmt_val(self.arg1)}"
        if self.op == "WRITE_NL":
            return "  WRITE_NL"
        return f"  {self.result} = {_fmt_val(self.arg1)} {self.op} {_fmt_val(self.arg2)}"

    def __str__(self) -> str:
        return self.format()


def _fmt_val(val: object) -> str:
    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"
    if isinstance(val, str):
        return val
    return repr(val)


@dataclass
class TACProgram:
    """Complete TAC instruction sequence produced from a validated CHAI Program."""

    instructions: list[TACInstruction] = field(default_factory=list)

    def format(self) -> str:
        return "\n".join(instr.format() for instr in self.instructions)


class TACGenerator:
    """Translates a semantically validated CHAI AST into Three-Address Code (TAC)."""

    def __init__(self) -> None:
        self._temp_counter = 0
        self._label_counter = 0
        self._instructions: list[TACInstruction] = []
        self._break_stack: list[str] = []
        self._semantic: SemanticResult | None = None
        self._sym_names: dict[int, str] = {}
        self._used_names: set[str] = set()

    def _new_temp(self) -> str:
        self._temp_counter += 1
        return f"t{self._temp_counter}"

    def _new_label(self) -> str:
        self._label_counter += 1
        return f"L{self._label_counter}"

    def _emit(
        self, op: str, arg1: object = None, arg2: object = None, result: str | None = None
    ) -> TACInstruction:
        instr = TACInstruction(op=op, arg1=arg1, arg2=arg2, result=result)
        self._instructions.append(instr)
        return instr

    def _reset_function_names(self) -> None:
        self._sym_names.clear()
        self._used_names.clear()

    def _tac_name(self, sym: Symbol) -> str:
        sid = id(sym)
        if sid in self._sym_names:
            return self._sym_names[sid]
        candidate = sym.name
        if candidate in self._used_names:
            suffix = 2
            while f"{sym.name}_{suffix}" in self._used_names:
                suffix += 1
            candidate = f"{sym.name}_{suffix}"
        self._used_names.add(candidate)
        self._sym_names[sid] = candidate
        return candidate

    def _node_tac_name(self, node: object, fallback: str) -> str:
        if self._semantic is not None and id(node) in self._semantic.resolved_symbols:
            return self._tac_name(self._semantic.resolved_symbols[id(node)])
        return fallback

    def _expr_type(self, expr: Expr) -> str | None:
        if self._semantic is not None:
            return self._semantic.expr_types.get(id(expr))
        return None

    def _maybe_widen(self, operand: object, target_type: str, source_type: str | None) -> object:
        if target_type == "DECIMAL" and source_type == "WHOLE":
            t = self._new_temp()
            self._emit("WIDEN", arg1=operand, result=t)
            return t
        return operand

    def generate(
        self, program: Program, semantic_result: SemanticResult | None = None
    ) -> TACProgram:
        """Run semantic analysis if needed, then emit TAC for Main and all METHODs."""
        if semantic_result is None:
            semantic_result = SemanticAnalyzer().analyze(program)
        self._semantic = semantic_result
        self._temp_counter = 0
        self._label_counter = 0
        self._instructions = []
        self._break_stack = []

        # Emit Main first as program entry, followed by all top-level METHODs
        self._emit_main(program)
        for method in program.methods:
            self._emit_method(method)

        return TACProgram(list(self._instructions))

    def _emit_main(self, program: Program) -> None:
        self._reset_function_names()
        self._emit("FUNC_BEGIN", arg1="Main")
        self._emit_block_stmts(program.main.body.statements)
        if not self._instructions or self._instructions[-1].op != "RETURN":
            self._emit("RETURN")
        self._emit("FUNC_END", arg1="Main")

    def _emit_method(self, method: MethodDecl) -> None:
        self._reset_function_names()
        assert self._semantic is not None
        overloads = self._semantic.symbol_table.lookup_methods(method.name)
        mangled = method.name
        for sym in overloads:
            if sym.line == method.line and sym.column == method.column:
                mangled = sym.mangled_name or method.name
                break

        self._emit("FUNC_BEGIN", arg1=mangled)
        for param in method.params:
            p_name = self._node_tac_name(param, param.name)
            self._emit("PARAM_DEF", arg1=p_name)

        self._emit_block_stmts(method.body.statements)
        if method.return_type == "VOID" and (
            not self._instructions or self._instructions[-1].op != "RETURN"
        ):
            self._emit("RETURN")
        self._emit("FUNC_END", arg1=mangled)

    def _emit_block_stmts(self, stmts: list[Stmt]) -> None:
        for stmt in stmts:
            self._emit_stmt(stmt)

    def _emit_stmt(self, stmt: Stmt) -> None:
        if isinstance(stmt, Block):
            self._emit_block_stmts(stmt.statements)
            return

        if isinstance(stmt, VarDecl):
            var_name = self._node_tac_name(stmt, stmt.name)
            if stmt.initializer is not None:
                val = self._emit_expr(stmt.initializer)
                val = self._maybe_widen(val, stmt.var_type, self._expr_type(stmt.initializer))
            else:
                val = DEFAULT_VALUES[stmt.var_type]
            self._emit("ASSIGN", arg1=val, result=var_name)
            return

        if isinstance(stmt, ArrayDecl):
            arr_name = self._node_tac_name(stmt, stmt.name)
            self._emit("ALLOC_ARR", arg1=stmt.size, arg2=stmt.elem_type, result=arr_name)
            if stmt.initializers is not None:
                for idx, init_expr in enumerate(stmt.initializers):
                    val = self._emit_expr(init_expr)
                    val = self._maybe_widen(val, stmt.elem_type, self._expr_type(init_expr))
                    self._emit("ARRAY_STORE", arg1=idx, arg2=val, result=arr_name)
            else:
                default_val = DEFAULT_VALUES[stmt.elem_type]
                for idx in range(stmt.size):
                    self._emit("ARRAY_STORE", arg1=idx, arg2=default_val, result=arr_name)
            return

        if isinstance(stmt, AssignStmt):
            val = self._emit_expr(stmt.value)
            target_type = self._expr_type(stmt.target)
            if target_type is not None:
                val = self._maybe_widen(val, target_type, self._expr_type(stmt.value))
            if isinstance(stmt.target, IdentifierExpr):
                t_name = self._node_tac_name(stmt.target, stmt.target.name)
                self._emit("ASSIGN", arg1=val, result=t_name)
            else:
                arr_name = self._node_tac_name(stmt.target, stmt.target.name)
                idx = self._emit_expr(stmt.target.index)
                self._emit("ARRAY_STORE", arg1=idx, arg2=val, result=arr_name)
            return

        if isinstance(stmt, ServeStmt):
            arg_vals = [self._emit_expr(arg) for arg in stmt.args]
            for v in arg_vals:
                self._emit("WRITE", arg1=v)
            self._emit("WRITE_NL")
            return

        if isinstance(stmt, TakeStmt):
            target_type = self._expr_type(stmt.target) or "TEXT"
            if isinstance(stmt.target, IdentifierExpr):
                t_name = self._node_tac_name(stmt.target, stmt.target.name)
                self._emit("READ", arg1=target_type, result=t_name)
            else:
                arr_name = self._node_tac_name(stmt.target, stmt.target.name)
                idx = self._emit_expr(stmt.target.index)
                tmp = self._new_temp()
                self._emit("READ", arg1=target_type, result=tmp)
                self._emit("ARRAY_STORE", arg1=idx, arg2=tmp, result=arr_name)
            return

        if isinstance(stmt, IfStmt):
            self._emit_if(stmt)
            return

        if isinstance(stmt, ChooseStmt):
            self._emit_choose(stmt)
            return

        if isinstance(stmt, RepeatStmt):
            self._emit_repeat(stmt)
            return

        if isinstance(stmt, WhileStmt):
            self._emit_while(stmt)
            return

        if isinstance(stmt, DoWhileStmt):
            self._emit_do_while(stmt)
            return

        if isinstance(stmt, ReturnStmt):
            if stmt.value is not None:
                val = self._emit_expr(stmt.value)
                self._emit("RETURN", arg1=val)
            else:
                self._emit("RETURN")
            return

        if isinstance(stmt, BreakStmt):
            assert self._break_stack, "BREAK outside loop or CHOOSE"
            self._emit("GOTO", arg1=self._break_stack[-1])
            return

        if isinstance(stmt, CallStmt):
            self._emit_call(stmt.name, stmt.args, id(stmt), want_result=False)
            return

        raise ValueError(f"Unsupported statement in TAC generator: {type(stmt).__name__}")

    def _emit_if(self, stmt: IfStmt) -> None:
        cond = self._emit_expr(stmt.condition)
        if stmt.else_branch is None:
            l_end = self._new_label()
            self._emit("IF_FALSE", arg1=cond, arg2=l_end)
            self._emit_block_stmts(stmt.then_block.statements)
            self._emit("LABEL", arg1=l_end)
            return

        l_else = self._new_label()
        l_end = self._new_label()
        self._emit("IF_FALSE", arg1=cond, arg2=l_else)
        self._emit_block_stmts(stmt.then_block.statements)
        self._emit("GOTO", arg1=l_end)
        self._emit("LABEL", arg1=l_else)
        if isinstance(stmt.else_branch, IfStmt):
            self._emit_if(stmt.else_branch)
        else:
            self._emit_block_stmts(stmt.else_branch.statements)
        self._emit("LABEL", arg1=l_end)

    def _emit_choose(self, stmt: ChooseStmt) -> None:
        sel = self._emit_expr(stmt.selector)
        case_labels = [self._new_label() for _ in stmt.cases]
        l_default = self._new_label() if stmt.default_clause is not None else None
        l_end = self._new_label()

        for case, label in zip(stmt.cases, case_labels):
            case_val = self._emit_expr(case.value)
            cmp_t = self._new_temp()
            self._emit("==", arg1=sel, arg2=case_val, result=cmp_t)
            self._emit("IF_TRUE", arg1=cmp_t, arg2=label)

        self._emit("GOTO", arg1=l_default if l_default is not None else l_end)

        self._break_stack.append(l_end)
        try:
            for case, label in zip(stmt.cases, case_labels):
                self._emit("LABEL", arg1=label)
                self._emit_block_stmts(case.statements)

            if stmt.default_clause is not None and l_default is not None:
                self._emit("LABEL", arg1=l_default)
                self._emit_block_stmts(stmt.default_clause.statements)
        finally:
            self._break_stack.pop()

        self._emit("LABEL", arg1=l_end)

    def _emit_repeat(self, stmt: RepeatStmt) -> None:
        if stmt.init is not None:
            self._emit_stmt(stmt.init)
        l_start = self._new_label()
        l_end = self._new_label()

        self._emit("LABEL", arg1=l_start)
        if stmt.condition is not None:
            cond = self._emit_expr(stmt.condition)
            self._emit("IF_FALSE", arg1=cond, arg2=l_end)

        self._break_stack.append(l_end)
        try:
            self._emit_block_stmts(stmt.body.statements)
        finally:
            self._break_stack.pop()

        if stmt.update is not None:
            self._emit_stmt(stmt.update)
        self._emit("GOTO", arg1=l_start)
        self._emit("LABEL", arg1=l_end)

    def _emit_while(self, stmt: WhileStmt) -> None:
        l_start = self._new_label()
        l_end = self._new_label()
        self._emit("LABEL", arg1=l_start)
        cond = self._emit_expr(stmt.condition)
        self._emit("IF_FALSE", arg1=cond, arg2=l_end)

        self._break_stack.append(l_end)
        try:
            self._emit_block_stmts(stmt.body.statements)
        finally:
            self._break_stack.pop()

        self._emit("GOTO", arg1=l_start)
        self._emit("LABEL", arg1=l_end)

    def _emit_do_while(self, stmt: DoWhileStmt) -> None:
        l_start = self._new_label()
        l_end = self._new_label()
        self._emit("LABEL", arg1=l_start)

        self._break_stack.append(l_end)
        try:
            self._emit_block_stmts(stmt.body.statements)
        finally:
            self._break_stack.pop()

        cond = self._emit_expr(stmt.condition)
        self._emit("IF_TRUE", arg1=cond, arg2=l_start)
        self._emit("LABEL", arg1=l_end)

    # ------------------------------------------------------------------
    # Expressions (including short-circuit AND / OR)
    # ------------------------------------------------------------------

    def _emit_expr(self, expr: Expr) -> object:
        if isinstance(expr, LiteralExpr):
            if expr.literal_type == "TEXT":
                return f'"{expr.value}"'
            if expr.literal_type == "LETTER":
                return f"'{expr.value}'"
            return expr.value

        if isinstance(expr, IdentifierExpr):
            return self._node_tac_name(expr, expr.name)

        if isinstance(expr, ArrayAccessExpr):
            arr_name = self._node_tac_name(expr, expr.name)
            idx = self._emit_expr(expr.index)
            t = self._new_temp()
            self._emit("ARRAY_LOAD", arg1=arr_name, arg2=idx, result=t)
            return t

        if isinstance(expr, CallExpr):
            res = self._emit_call(expr.name, expr.args, id(expr), want_result=True)
            assert res is not None
            return res

        if isinstance(expr, UnaryExpr):
            operand = self._emit_expr(expr.operand)
            t = self._new_temp()
            op = "NOT" if expr.operator == "NOT" else f"UNARY {expr.operator}"
            self._emit(op, arg1=operand, result=t)
            return t

        if isinstance(expr, BinaryExpr):
            if expr.operator == "AND":
                return self._emit_short_circuit_and(expr)
            if expr.operator == "OR":
                return self._emit_short_circuit_or(expr)

            left = self._emit_expr(expr.left)
            right = self._emit_expr(expr.right)

            # Explicit widening for mixed WHOLE / DECIMAL binary operations
            l_type = self._expr_type(expr.left)
            r_type = self._expr_type(expr.right)
            if l_type == "DECIMAL" and r_type == "WHOLE":
                right = self._maybe_widen(right, "DECIMAL", "WHOLE")
            elif r_type == "DECIMAL" and l_type == "WHOLE":
                left = self._maybe_widen(left, "DECIMAL", "WHOLE")

            t = self._new_temp()
            self._emit(expr.operator, arg1=left, arg2=right, result=t)
            return t

        raise ValueError(f"Unsupported expression in TAC generator: {type(expr).__name__}")

    def _emit_short_circuit_and(self, expr: BinaryExpr) -> str:
        res = self._new_temp()
        l_false = self._new_label()
        l_end = self._new_label()
        left = self._emit_expr(expr.left)
        self._emit("IF_FALSE", arg1=left, arg2=l_false)
        right = self._emit_expr(expr.right)
        self._emit("ASSIGN", arg1=right, result=res)
        self._emit("GOTO", arg1=l_end)
        self._emit("LABEL", arg1=l_false)
        self._emit("ASSIGN", arg1=False, result=res)
        self._emit("LABEL", arg1=l_end)
        return res

    def _emit_short_circuit_or(self, expr: BinaryExpr) -> str:
        res = self._new_temp()
        l_true = self._new_label()
        l_end = self._new_label()
        left = self._emit_expr(expr.left)
        self._emit("IF_TRUE", arg1=left, arg2=l_true)
        right = self._emit_expr(expr.right)
        self._emit("ASSIGN", arg1=right, result=res)
        self._emit("GOTO", arg1=l_end)
        self._emit("LABEL", arg1=l_true)
        self._emit("ASSIGN", arg1=True, result=res)
        self._emit("LABEL", arg1=l_end)
        return res

    def _emit_call(
        self, name: str, args: list[Expr], node_id: int, want_result: bool
    ) -> str | None:
        resolved = (
            self._semantic.resolved_calls.get(node_id)
            if self._semantic is not None
            else None
        )
        target_name = resolved.mangled_name if resolved and resolved.mangled_name else name
        param_types = resolved.param_types if resolved else ()

        evaluated_args: list[object] = []
        for idx, arg in enumerate(args):
            val = self._emit_expr(arg)
            if idx < len(param_types):
                val = self._maybe_widen(val, param_types[idx], self._expr_type(arg))
            evaluated_args.append(val)

        for val in evaluated_args:
            self._emit("PARAM", arg1=val)

        res = self._new_temp() if want_result else None
        self._emit("CALL", arg1=target_name, arg2=len(evaluated_args), result=res)
        return res
