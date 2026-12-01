"""Educational SDD (S-attributed, L-attributed), dependency graph, and SDT demonstrations."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any

from compiler.ast_nodes import BinaryExpr, Expr, IdentifierExpr, LiteralExpr


@dataclass
class AnnotatedNode:
    """Parse-tree node storing synthesized and inherited attributes."""

    node_id: int
    symbol: str
    lexeme: str | None = None
    children: list[AnnotatedNode] = field(default_factory=list)
    attrs: dict[str, Any] = field(default_factory=dict)


class DependencyGraph:
    """Directed attribute dependency graph with topological sort verification."""

    def __init__(self) -> None:
        self.nodes: list[str] = []
        self.edges: list[tuple[str, str]] = []
        self._node_set: set[str] = set()

    def add_node(self, label: str) -> None:
        if label not in self._node_set:
            self._node_set.add(label)
            self.nodes.append(label)

    def add_edge(self, src: str, dst: str) -> None:
        self.add_node(src)
        self.add_node(dst)
        if (src, dst) not in self.edges:
            self.edges.append((src, dst))

    def topological_order(self) -> list[str]:
        """Compute a valid evaluation order using Kahn's algorithm."""
        indegree: dict[str, int] = {n: 0 for n in self.nodes}
        adj: dict[str, list[str]] = {n: [] for n in self.nodes}
        for src, dst in self.edges:
            adj[src].append(dst)
            indegree[dst] += 1

        queue = deque(n for n in self.nodes if indegree[n] == 0)
        order: list[str] = []
        while queue:
            curr = queue.popleft()
            order.append(curr)
            for nxt in adj[curr]:
                indegree[nxt] -= 1
                if indegree[nxt] == 0:
                    queue.append(nxt)

        if len(order) != len(self.nodes):
            raise ValueError("Cycle detected in SDD dependency graph.")
        return order

    def format_graph(self) -> str:
        lines = ["Nodes: " + ", ".join(self.nodes), "Edges:"]
        for src, dst in self.edges:
            lines.append(f"  {src} -> {dst}")
        lines.append("Topological order: " + " -> ".join(self.topological_order()))
        return "\n".join(lines)


def format_annotated_tree(node: AnnotatedNode) -> str:
    """Render an annotated parse tree showing each node's attributes."""
    lines: list[str] = []

    def _visit(curr: AnnotatedNode, prefix: str, is_last: bool, is_root: bool) -> None:
        conn = "" if is_root else ("└── " if is_last else "├── ")
        attr_items = []
        for k, v in curr.attrs.items():
            if k == "ast":
                attr_items.append(f"ast={type(v).__name__}")
            else:
                attr_items.append(f"{k}={v!r}")
        attr_str = f" [{', '.join(attr_items)}]" if attr_items else ""
        lex_str = f" ({curr.lexeme})" if curr.lexeme is not None else ""
        lines.append(f"{prefix}{conn}{curr.symbol}{lex_str}{attr_str}")
        child_prefix = prefix + ("" if is_root else ("    " if is_last else "│   "))
        for idx, child in enumerate(curr.children):
            _visit(child, child_prefix, idx == len(curr.children) - 1, False)

    _visit(node, "", True, True)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 1. S-Attributed SDD: Bottom-up Expression Evaluation + AST Construction
# ---------------------------------------------------------------------------


class _SAttributedExprBuilder:
    """Builds a left-recursive-shaped parse tree for S-attributed evaluation."""

    def __init__(self, tokens: list[str]) -> None:
        self.tokens = tokens
        self.pos = 0
        self._next_id = 1

    def _new_node(
        self, symbol: str, lexeme: str | None = None, children: list[AnnotatedNode] | None = None
    ) -> AnnotatedNode:
        node = AnnotatedNode(self._next_id, symbol, lexeme, children or [])
        self._next_id += 1
        return node

    def _peek(self) -> str | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _consume(self) -> str:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse(self) -> AnnotatedNode:
        root = self._parse_e()
        if self._peek() is not None:
            raise ValueError(f"Unexpected token {self._peek()!r} in SDD expression")
        return root

    def _parse_e(self) -> AnnotatedNode:
        left = self._new_node("E", children=[self._parse_t()])
        while self._peek() in ("+", "-"):
            op = self._consume()
            op_node = self._new_node(op, lexeme=op)
            right_t = self._parse_t()
            left = self._new_node("E", children=[left, op_node, right_t])
        return left

    def _parse_t(self) -> AnnotatedNode:
        left = self._new_node("T", children=[self._parse_f()])
        while self._peek() in ("*", "/"):
            op = self._consume()
            op_node = self._new_node(op, lexeme=op)
            right_f = self._parse_f()
            left = self._new_node("T", children=[left, op_node, right_f])
        return left

    def _parse_f(self) -> AnnotatedNode:
        tok = self._peek()
        if tok == "(":
            lp = self._new_node("(", lexeme=self._consume())
            inner = self._parse_e()
            if self._peek() != ")":
                raise ValueError("Expected ')' in SDD expression")
            rp = self._new_node(")", lexeme=self._consume())
            return self._new_node("F", children=[lp, inner, rp])
        if tok is None:
            raise ValueError("Unexpected end of SDD expression")
        self._consume()
        if tok.isdigit():
            leaf = self._new_node("num", lexeme=tok)
        else:
            leaf = self._new_node("id", lexeme=tok)
        return self._new_node("F", children=[leaf])


def evaluate_s_attributed_expr(
    tokens: list[str], env: dict[str, int | float] | None = None
) -> tuple[AnnotatedNode, DependencyGraph]:
    """Evaluate synthesized attributes (val, ast) bottom-up and build a dependency graph."""
    env = env or {}
    root = _SAttributedExprBuilder(tokens).parse()
    dep = DependencyGraph()

    def _tag(n: AnnotatedNode, attr: str) -> str:
        return f"{n.symbol}#{n.node_id}.{attr}"

    def _eval(node: AnnotatedNode) -> None:
        for child in node.children:
            _eval(child)

        if node.symbol == "num":
            val = int(node.lexeme or "0")
            node.attrs["val"] = val
            node.attrs["ast"] = LiteralExpr(1, 1, val, "WHOLE")
            dep.add_node(_tag(node, "val"))
            dep.add_node(_tag(node, "ast"))
            return

        if node.symbol == "id":
            name = node.lexeme or ""
            val = env.get(name, 0)
            node.attrs["val"] = val
            node.attrs["ast"] = IdentifierExpr(1, 1, name)
            dep.add_node(_tag(node, "val"))
            dep.add_node(_tag(node, "ast"))
            return

        if node.symbol == "F":
            if len(node.children) == 1:
                c = node.children[0]
                node.attrs["val"] = c.attrs["val"]
                node.attrs["ast"] = c.attrs["ast"]
                dep.add_edge(_tag(c, "val"), _tag(node, "val"))
                dep.add_edge(_tag(c, "ast"), _tag(node, "ast"))
            else:
                inner = node.children[1]
                node.attrs["val"] = inner.attrs["val"]
                node.attrs["ast"] = inner.attrs["ast"]
                dep.add_edge(_tag(inner, "val"), _tag(node, "val"))
                dep.add_edge(_tag(inner, "ast"), _tag(node, "ast"))
            return

        if node.symbol in ("E", "T"):
            if len(node.children) == 1:
                c = node.children[0]
                node.attrs["val"] = c.attrs["val"]
                node.attrs["ast"] = c.attrs["ast"]
                dep.add_edge(_tag(c, "val"), _tag(node, "val"))
                dep.add_edge(_tag(c, "ast"), _tag(node, "ast"))
            else:
                left, op_node, right = node.children
                op = op_node.lexeme or "+"
                l_val = left.attrs["val"]
                r_val = right.attrs["val"]
                if op == "+":
                    res = l_val + r_val
                elif op == "-":
                    res = l_val - r_val
                elif op == "*":
                    res = l_val * r_val
                else:
                    res = l_val / r_val
                node.attrs["val"] = res
                node.attrs["ast"] = BinaryExpr(
                    1, 1, left.attrs["ast"], op, right.attrs["ast"]
                )
                dep.add_edge(_tag(left, "val"), _tag(node, "val"))
                dep.add_edge(_tag(right, "val"), _tag(node, "val"))
                dep.add_edge(_tag(left, "ast"), _tag(node, "ast"))
                dep.add_edge(_tag(right, "ast"), _tag(node, "ast"))

    _eval(root)
    return root, dep


# ---------------------------------------------------------------------------
# 2. L-Attributed SDD: Type Propagation (D -> T L) & LL(1) Expression Tail
# ---------------------------------------------------------------------------


def evaluate_l_attributed_decl(
    type_keyword: str, identifiers: list[str]
) -> tuple[AnnotatedNode, list[tuple[str, str]], DependencyGraph]:
    """Demonstrate L-attributed inherited type propagation in D -> T L, L -> id , L | id."""
    if not identifiers:
        raise ValueError("Identifier list must not be empty.")

    next_id = 1

    def mk(sym: str, lex: str | None = None, children: list[AnnotatedNode] | None = None) -> AnnotatedNode:
        nonlocal next_id
        n = AnnotatedNode(next_id, sym, lex, children or [])
        next_id += 1
        return n

    t_leaf = mk(type_keyword, type_keyword)
    t_node = mk("T", children=[t_leaf])

    # Build right-recursive L chain from identifiers
    l_chain: AnnotatedNode | None = None
    for idx in range(len(identifiers) - 1, -1, -1):
        id_node = mk("id", identifiers[idx])
        if l_chain is None:
            l_chain = mk("L", children=[id_node])
        else:
            comma = mk(",", ",")
            l_chain = mk("L", children=[id_node, comma, l_chain])

    assert l_chain is not None
    root = mk("D", children=[t_node, l_chain])
    dep = DependencyGraph()
    collected: list[tuple[str, str]] = []

    def tag(n: AnnotatedNode, attr: str) -> str:
        return f"{n.symbol}#{n.node_id}.{attr}"

    # Top-down left-to-right L-attributed pass
    t_node.attrs["type"] = type_keyword
    dep.add_node(tag(t_node, "type"))

    l_chain.attrs["in_type"] = t_node.attrs["type"]
    dep.add_edge(tag(t_node, "type"), tag(l_chain, "in_type"))

    curr = l_chain
    while curr is not None:
        id_child = curr.children[0]
        id_child.attrs["type"] = curr.attrs["in_type"]
        dep.add_edge(tag(curr, "in_type"), tag(id_child, "type"))
        collected.append((id_child.lexeme or "", id_child.attrs["type"]))

        if len(curr.children) == 3:
            nxt_l = curr.children[2]
            nxt_l.attrs["in_type"] = curr.attrs["in_type"]
            dep.add_edge(tag(curr, "in_type"), tag(nxt_l, "in_type"))
            curr = nxt_l
        else:
            curr = None

    root.attrs["entries"] = list(collected)
    return root, collected, dep


def evaluate_l_attributed_expr(
    tokens: list[str], env: dict[str, int | float] | None = None
) -> tuple[AnnotatedNode, DependencyGraph]:
    """Demonstrate L-attributed LL(1) expression evaluation: E -> T E', E' -> + T E' | - T E' | ε."""
    env = env or {}
    pos = 0
    next_id = 1
    dep = DependencyGraph()

    def mk(sym: str, lex: str | None = None, children: list[AnnotatedNode] | None = None) -> AnnotatedNode:
        nonlocal next_id
        n = AnnotatedNode(next_id, sym, lex, children or [])
        next_id += 1
        return n

    def tag(n: AnnotatedNode, attr: str) -> str:
        return f"{n.symbol}#{n.node_id}.{attr}"

    def parse_t() -> AnnotatedNode:
        nonlocal pos
        tok = tokens[pos]
        pos += 1
        val = int(tok) if tok.isdigit() else env.get(tok, 0)
        leaf = mk("num" if tok.isdigit() else "id", tok)
        leaf.attrs["val"] = val
        t_node = mk("T", children=[leaf])
        t_node.attrs["val"] = val
        dep.add_edge(tag(leaf, "val"), tag(t_node, "val"))
        return t_node

    def parse_e_prime(inh_val: int | float, inh_src: tuple[AnnotatedNode, str]) -> AnnotatedNode:
        nonlocal pos
        if pos < len(tokens) and tokens[pos] in ("+", "-"):
            op = tokens[pos]
            pos += 1
            op_node = mk(op, op)
            t_node = parse_t()
            ep_node = mk("E'", children=[op_node, t_node])
            ep_node.attrs["inh"] = inh_val
            dep.add_edge(tag(inh_src[0], inh_src[1]), tag(ep_node, "inh"))

            next_inh = inh_val + t_node.attrs["val"] if op == "+" else inh_val - t_node.attrs["val"]
            ep_child = parse_e_prime(next_inh, (t_node, "val"))
            dep.add_edge(tag(ep_node, "inh"), tag(ep_child, "inh"))
            ep_node.children.append(ep_child)
            ep_node.attrs["syn"] = ep_child.attrs["syn"]
            dep.add_edge(tag(ep_child, "syn"), tag(ep_node, "syn"))
            return ep_node

        eps = mk("ε", "ε")
        ep_node = mk("E'", children=[eps])
        ep_node.attrs["inh"] = inh_val
        ep_node.attrs["syn"] = inh_val
        dep.add_edge(tag(inh_src[0], inh_src[1]), tag(ep_node, "inh"))
        dep.add_edge(tag(ep_node, "inh"), tag(ep_node, "syn"))
        return ep_node

    t0 = parse_t()
    ep0 = parse_e_prime(t0.attrs["val"], (t0, "val"))
    e_root = mk("E", children=[t0, ep0])
    e_root.attrs["val"] = ep0.attrs["syn"]
    dep.add_edge(tag(ep0, "syn"), tag(e_root, "val"))

    if pos != len(tokens):
        raise ValueError(f"Unexpected trailing token {tokens[pos]!r}")
    return e_root, dep


# ---------------------------------------------------------------------------
# 3. Syntax-Directed Translation (SDT) Educational Action Traces
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SDTActionRecord:
    production: str
    semantic_rule: str
    emitted_code: tuple[str, ...]


def demonstrate_sdt_actions() -> list[SDTActionRecord]:
    """Return concrete SDT translation actions for CHAI expressions, assignments, IF, and WHILE."""
    return [
        SDTActionRecord(
            production="E -> E1 + T",
            semantic_rule="{ E.place = new_temp(); emit(E.place, '=', E1.place, '+', T.place); }",
            emitted_code=("t1 = a + b",),
        ),
        SDTActionRecord(
            production="S -> SET id = E ;",
            semantic_rule="{ sym = lookup(id.lexeme); check_assignable(sym.type, E.type); emit(id.lexeme, '=', E.place); }",
            emitted_code=("t1 = a + b", "total = t1"),
        ),
        SDTActionRecord(
            production="S -> IF ( B ) { S1 } OTHERWISE { S2 }",
            semantic_rule=(
                "{ L_else = new_label(); L_end = new_label(); "
                "emit('IF_FALSE', B.place, 'GOTO', L_else); S1.code; "
                "emit('GOTO', L_end); emit_label(L_else); S2.code; emit_label(L_end); }"
            ),
            emitted_code=(
                "t1 = age >= 18",
                "IF_FALSE t1 GOTO L1",
                "SERVE \"Eligible\"",
                "GOTO L2",
                "L1:",
                "SERVE \"Not eligible\"",
                "L2:",
            ),
        ),
        SDTActionRecord(
            production="S -> WHILE ( B ) { S1 }",
            semantic_rule=(
                "{ L_start = new_label(); L_exit = new_label(); emit_label(L_start); "
                "emit('IF_FALSE', B.place, 'GOTO', L_exit); S1.code; "
                "emit('GOTO', L_start); emit_label(L_exit); }"
            ),
            emitted_code=(
                "L1:",
                "t1 = age > 0",
                "IF_FALSE t1 GOTO L2",
                "t2 = age - 1",
                "age = t2",
                "GOTO L1",
                "L2:",
            ),
        ),
    ]
