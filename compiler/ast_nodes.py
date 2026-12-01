"""Abstract Syntax Tree (AST) node definitions and tree visualization for CHAI."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ASTNode:
    """Base class for all CHAI AST nodes with source position metadata."""

    line: int
    column: int


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------


@dataclass
class Expr(ASTNode):
    """Base class for all expression AST nodes."""


@dataclass
class LiteralExpr(Expr):
    value: int | float | str | bool
    literal_type: str  # "WHOLE", "DECIMAL", "LETTER", "TEXT", "BOOLEAN"


@dataclass
class IdentifierExpr(Expr):
    name: str


@dataclass
class ArrayAccessExpr(Expr):
    name: str
    index: Expr


@dataclass
class CallExpr(Expr):
    name: str
    args: list[Expr] = field(default_factory=list)


@dataclass
class UnaryExpr(Expr):
    operator: str
    operand: Expr


@dataclass
class BinaryExpr(Expr):
    left: Expr
    operator: str
    right: Expr


# ---------------------------------------------------------------------------
# Statements & Clauses
# ---------------------------------------------------------------------------


@dataclass
class Stmt(ASTNode):
    """Base class for all statement AST nodes."""


@dataclass
class Block(Stmt):
    statements: list[Stmt] = field(default_factory=list)


@dataclass
class VarDecl(Stmt):
    var_type: str
    name: str
    initializer: Expr | None = None


@dataclass
class ArrayDecl(Stmt):
    elem_type: str
    name: str
    size: int
    initializers: list[Expr] | None = None


@dataclass
class AssignStmt(Stmt):
    target: IdentifierExpr | ArrayAccessExpr
    value: Expr


@dataclass
class ServeStmt(Stmt):
    args: list[Expr] = field(default_factory=list)


@dataclass
class TakeStmt(Stmt):
    target: IdentifierExpr | ArrayAccessExpr


@dataclass
class IfStmt(Stmt):
    condition: Expr
    then_block: Block
    else_branch: Block | IfStmt | None = None


@dataclass
class CaseClause(ASTNode):
    value: LiteralExpr | UnaryExpr
    statements: list[Stmt] = field(default_factory=list)


@dataclass
class DefaultClause(ASTNode):
    statements: list[Stmt] = field(default_factory=list)


@dataclass
class ChooseStmt(Stmt):
    selector: Expr
    cases: list[CaseClause] = field(default_factory=list)
    default_clause: DefaultClause | None = None


@dataclass
class RepeatStmt(Stmt):
    init: VarDecl | AssignStmt | None
    condition: Expr | None
    update: AssignStmt | None
    body: Block


@dataclass
class WhileStmt(Stmt):
    condition: Expr
    body: Block


@dataclass
class DoWhileStmt(Stmt):
    body: Block
    condition: Expr


@dataclass
class ReturnStmt(Stmt):
    value: Expr | None = None


@dataclass
class BreakStmt(Stmt):
    pass


@dataclass
class CallStmt(Stmt):
    name: str
    args: list[Expr] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Program & Function Declarations
# ---------------------------------------------------------------------------


@dataclass
class Param(ASTNode):
    param_type: str
    name: str


@dataclass
class MethodDecl(ASTNode):
    return_type: str
    name: str
    params: list[Param]
    body: Block


@dataclass
class MainRecipe(ASTNode):
    name: str
    body: Block


@dataclass
class Program(ASTNode):
    methods: list[MethodDecl]
    main: MainRecipe


# ---------------------------------------------------------------------------
# Readable AST Tree Visualizer
# ---------------------------------------------------------------------------


def _node_label_and_children(node: ASTNode) -> tuple[str, list[tuple[str, object]]]:
    """Return a concise display label and named child entries for an ASTNode."""
    if isinstance(node, Program):
        children: list[tuple[str, object]] = [("methods", node.methods), ("main", node.main)]
        return "Program", children
    if isinstance(node, MainRecipe):
        return f"MainRecipe({node.name})", [("body", node.body)]
    if isinstance(node, MethodDecl):
        params_str = ", ".join(f"{p.param_type} {p.name}" for p in node.params)
        return f"MethodDecl({node.return_type} {node.name}({params_str}))", [("body", node.body)]
    if isinstance(node, Param):
        return f"Param({node.param_type} {node.name})", []
    if isinstance(node, Block):
        return "Block", [(f"[{i}]", s) for i, s in enumerate(node.statements)]
    if isinstance(node, VarDecl):
        children = [("init", node.initializer)] if node.initializer is not None else []
        return f"VarDecl({node.var_type} {node.name})", children
    if isinstance(node, ArrayDecl):
        children = (
            [("initializers", node.initializers)] if node.initializers is not None else []
        )
        return f"ArrayDecl({node.elem_type} {node.name}[{node.size}])", children
    if isinstance(node, AssignStmt):
        return "AssignStmt", [("target", node.target), ("value", node.value)]
    if isinstance(node, ServeStmt):
        return "ServeStmt", [(f"arg[{i}]", a) for i, a in enumerate(node.args)]
    if isinstance(node, TakeStmt):
        return "TakeStmt", [("target", node.target)]
    if isinstance(node, IfStmt):
        children = [("cond", node.condition), ("then", node.then_block)]
        if node.else_branch is not None:
            children.append(("otherwise", node.else_branch))
        return "IfStmt", children
    if isinstance(node, ChooseStmt):
        children = [("selector", node.selector), ("cases", node.cases)]
        if node.default_clause is not None:
            children.append(("default", node.default_clause))
        return "ChooseStmt", children
    if isinstance(node, CaseClause):
        return "CaseClause", [("value", node.value), ("stmts", node.statements)]
    if isinstance(node, DefaultClause):
        return "DefaultClause", [(f"[{i}]", s) for i, s in enumerate(node.statements)]
    if isinstance(node, RepeatStmt):
        children = []
        if node.init is not None:
            children.append(("init", node.init))
        if node.condition is not None:
            children.append(("cond", node.condition))
        if node.update is not None:
            children.append(("update", node.update))
        children.append(("body", node.body))
        return "RepeatStmt", children
    if isinstance(node, WhileStmt):
        return "WhileStmt", [("cond", node.condition), ("body", node.body)]
    if isinstance(node, DoWhileStmt):
        return "DoWhileStmt", [("body", node.body), ("cond", node.condition)]
    if isinstance(node, ReturnStmt):
        children = [("value", node.value)] if node.value is not None else []
        return "ReturnStmt", children
    if isinstance(node, BreakStmt):
        return "BreakStmt", []
    if isinstance(node, CallStmt):
        return f"CallStmt({node.name})", [(f"arg[{i}]", a) for i, a in enumerate(node.args)]
    if isinstance(node, BinaryExpr):
        return f"BinaryExpr({node.operator})", [("left", node.left), ("right", node.right)]
    if isinstance(node, UnaryExpr):
        return f"UnaryExpr({node.operator})", [("operand", node.operand)]
    if isinstance(node, CallExpr):
        return f"CallExpr({node.name})", [(f"arg[{i}]", a) for i, a in enumerate(node.args)]
    if isinstance(node, ArrayAccessExpr):
        return f"ArrayAccess({node.name})", [("index", node.index)]
    if isinstance(node, IdentifierExpr):
        return f"Identifier({node.name})", []
    if isinstance(node, LiteralExpr):
        return f"Literal({node.literal_type}: {node.value!r})", []
    return type(node).__name__, []


def format_ast(node: ASTNode) -> str:
    """Render an ASTNode and its subtree as an indented Unicode tree."""
    lines: list[str] = []

    def _visit(curr: object, prefix: str, is_last: bool, role: str | None) -> None:
        connector = "" if role is None else ("└── " if is_last else "├── ")
        role_prefix = "" if role is None else f"{role}: "

        if isinstance(curr, list):
            lines.append(f"{prefix}{connector}{role_prefix}[{len(curr)}]")
            child_prefix = prefix + ("" if role is None else ("    " if is_last else "│   "))
            for i, item in enumerate(curr):
                _visit(item, child_prefix, i == len(curr) - 1, f"[{i}]")
            return

        if isinstance(curr, ASTNode):
            label, children = _node_label_and_children(curr)
            lines.append(f"{prefix}{connector}{role_prefix}{label}")
            child_prefix = prefix + ("" if role is None else ("    " if is_last else "│   "))
            for i, (child_role, child_val) in enumerate(children):
                _visit(child_val, child_prefix, i == len(children) - 1, child_role)
            return

        lines.append(f"{prefix}{connector}{role_prefix}{curr!r}")

    _visit(node, "", True, None)
    return "\n".join(lines)
