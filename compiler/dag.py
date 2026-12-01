"""Basic-block Directed Acyclic Graph (DAG) for common subexpression sharing."""

from __future__ import annotations

from dataclasses import dataclass, field

from compiler.ast_nodes import (
    AssignStmt,
    BinaryExpr,
    Expr,
    IdentifierExpr,
    LiteralExpr,
    Stmt,
    UnaryExpr,
    VarDecl,
)

COMMUTATIVE_OPS: frozenset[str] = frozenset({"+", "*", "==", "!="})


@dataclass
class DAGNode:
    """Single node inside a basic-block expression DAG."""

    node_id: int
    op: str  # "LEAF", binary operator, or "UNARY <op>"
    value: object = None
    left: int | None = None
    right: int | None = None
    labels: list[str] = field(default_factory=list)
    ref_count: int = 0

    def display(self, nodes: dict[int, DAGNode]) -> str:
        lbls = f" [{', '.join(self.labels)}]" if self.labels else ""
        if self.op == "LEAF":
            return f"#{self.node_id}: LEAF({self.value!r}){lbls}"
        if self.right is None:
            return f"#{self.node_id}: {self.op}(#{self.left}){lbls}"
        return f"#{self.node_id}: {self.op}(#{self.left}, #{self.right}){lbls}"


class BasicBlockDAG:
    """Constructs a value-numbered DAG over expressions in a basic block."""

    def __init__(self) -> None:
        self.nodes: dict[int, DAGNode] = {}
        self._next_id = 1
        self._expr_table: dict[tuple[str, int | None, int | None], int] = {}
        self._leaf_table: dict[tuple[str, object], int] = {}
        self.var_to_node: dict[str, int] = {}

    def _new_node(
        self,
        op: str,
        value: object = None,
        left: int | None = None,
        right: int | None = None,
    ) -> int:
        nid = self._next_id
        self._next_id += 1
        self.nodes[nid] = DAGNode(nid, op, value=value, left=left, right=right)
        return nid

    def _get_leaf(self, kind: str, value: object) -> int:
        if kind == "VAR" and isinstance(value, str) and value in self.var_to_node:
            nid = self.var_to_node[value]
            self.nodes[nid].ref_count += 1
            return nid

        key = (kind, (type(value), value))
        if key in self._leaf_table:
            nid = self._leaf_table[key]
            self.nodes[nid].ref_count += 1
            return nid

        nid = self._new_node("LEAF", value=value)
        if kind == "VAR" and isinstance(value, str):
            self.nodes[nid].labels.append(f"{value}_0")
            self.var_to_node[value] = nid
        self._leaf_table[key] = nid
        self.nodes[nid].ref_count = 1
        return nid

    def _get_op_node(
        self, op: str, left_id: int, right_id: int | None = None
    ) -> int:
        if right_id is not None and op in COMMUTATIVE_OPS and left_id > right_id:
            key = (op, right_id, left_id)
        else:
            key = (op, left_id, right_id)

        if key in self._expr_table:
            nid = self._expr_table[key]
            self.nodes[nid].ref_count += 1
            return nid

        nid = self._new_node(op, left=left_id, right=right_id)
        self._expr_table[key] = nid
        self.nodes[nid].ref_count = 1
        return nid

    def _attach_label(self, var_name: str, node_id: int) -> None:
        if var_name in self.var_to_node:
            old_id = self.var_to_node[var_name]
            old_labels = self.nodes[old_id].labels
            if var_name in old_labels:
                old_labels.remove(var_name)
        if var_name not in self.nodes[node_id].labels:
            self.nodes[node_id].labels.append(var_name)
        self.var_to_node[var_name] = node_id

    def add_expr(self, expr: Expr) -> int:
        """Insert a CHAI AST expression into the DAG and return its node ID."""
        if isinstance(expr, LiteralExpr):
            return self._get_leaf("CONST", expr.value)
        if isinstance(expr, IdentifierExpr):
            return self._get_leaf("VAR", expr.name)
        if isinstance(expr, UnaryExpr):
            child_id = self.add_expr(expr.operand)
            return self._get_op_node(f"UNARY {expr.operator}", child_id, None)
        if isinstance(expr, BinaryExpr):
            left_id = self.add_expr(expr.left)
            right_id = self.add_expr(expr.right)
            return self._get_op_node(expr.operator, left_id, right_id)
        raise TypeError(f"Unsupported expression type for basic-block DAG: {type(expr).__name__}")

    def add_statement(self, stmt: Stmt) -> int | None:
        """Process a CHAI VarDecl or AssignStmt with scalar IdentifierExpr target."""
        if isinstance(stmt, VarDecl) and stmt.initializer is not None:
            nid = self.add_expr(stmt.initializer)
            self._attach_label(stmt.name, nid)
            return nid
        if isinstance(stmt, AssignStmt) and isinstance(stmt.target, IdentifierExpr):
            nid = self.add_expr(stmt.value)
            self._attach_label(stmt.target.name, nid)
            return nid
        return None

    def add_triple(
        self, target: str, op: str, arg1: object, arg2: object | None = None
    ) -> int:
        """Insert a 3-address assignment (target = arg1 op arg2, or target = op arg1)."""
        def _operand(val: object) -> int:
            if isinstance(val, str) and val.isidentifier() and val not in ("TRUE", "FALSE"):
                return self._get_leaf("VAR", val)
            return self._get_leaf("CONST", val)

        if op == "ASSIGN":
            nid = _operand(arg1)
        elif arg2 is None:
            nid = self._get_op_node(f"UNARY {op}", _operand(arg1), None)
        else:
            nid = self._get_op_node(op, _operand(arg1), _operand(arg2))

        self._attach_label(target, nid)
        return nid

    @classmethod
    def from_stmts(cls, stmts: list[Stmt]) -> BasicBlockDAG:
        dag = cls()
        for stmt in stmts:
            dag.add_statement(stmt)
        return dag

    def common_subexpressions(self) -> list[DAGNode]:
        """Return non-leaf DAG nodes shared by multiple expressions/variables."""
        return [
            node
            for node in self.nodes.values()
            if node.op != "LEAF" and (node.ref_count > 1 or len(node.labels) > 1)
        ]

    def format_dag(self) -> str:
        lines = [self.nodes[nid].display(self.nodes) for nid in sorted(self.nodes)]
        shared = self.common_subexpressions()
        if shared:
            lines.append("Shared subexpressions:")
            for node in shared:
                lines.append(f"  {node.display(self.nodes)} (refs={node.ref_count})")
        return "\n".join(lines)
