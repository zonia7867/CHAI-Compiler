"""Control-Flow Graph (CFG) construction, dominators, and loop detection."""

from __future__ import annotations

from dataclasses import dataclass, field

from compiler.basic_blocks import BasicBlock, FunctionBlocks, partition_program
from compiler.tac import TACProgram


@dataclass(frozen=True)
class CFGEdge:
    """Directed edge between two basic blocks."""

    src: str
    dst: str
    kind: str  # "fallthrough", "jump", "branch_true", "branch_false", "loop_back"


@dataclass
class ControlFlowGraph:
    """Per-function Control-Flow Graph with predecessors, successors, and dominators."""

    function_name: str
    blocks: dict[str, BasicBlock]
    block_order: list[str]
    edges: list[CFGEdge] = field(default_factory=list)
    successors: dict[str, list[str]] = field(default_factory=dict)
    predecessors: dict[str, list[str]] = field(default_factory=dict)
    dominators: dict[str, set[str]] = field(default_factory=dict)
    back_edges: list[tuple[str, str]] = field(default_factory=list)

    @property
    def entry_block(self) -> str | None:
        return self.block_order[0] if self.block_order else None

    def natural_loop(self, tail: str, header: str) -> set[str]:
        """Compute the natural loop node set for a back-edge tail -> header."""
        loop_nodes: set[str] = {header, tail}
        stack = [tail] if tail != header else []
        while stack:
            curr = stack.pop()
            for pred in self.predecessors.get(curr, []):
                if pred not in loop_nodes:
                    loop_nodes.add(pred)
                    stack.append(pred)
        return loop_nodes

    def format_cfg(self) -> str:
        lines = [f"CFG for {self.function_name} (blocks={len(self.block_order)}):"]
        for edge in self.edges:
            tag = " [LOOP BACK]" if (edge.src, edge.dst) in self.back_edges else ""
            lines.append(f"  {edge.src} --({edge.kind})--> {edge.dst}{tag}")
        return "\n".join(lines)

    def to_mermaid(self) -> str:
        lines = ["flowchart TD"]
        for bid in self.block_order:
            safe = bid.replace(":", "_")
            lines.append(f'    {safe}["{bid}"]')
        for edge in self.edges:
            s_safe = edge.src.replace(":", "_")
            d_safe = edge.dst.replace(":", "_")
            label = f"{edge.kind} (loop)" if (edge.src, edge.dst) in self.back_edges else edge.kind
            lines.append(f'    {s_safe} -->|"{label}"| {d_safe}')
        return "\n".join(lines)


def build_cfg(func_blocks: FunctionBlocks) -> ControlFlowGraph:
    """Construct a ControlFlowGraph from a FunctionBlocks partition."""
    blocks = {b.block_id: b for b in func_blocks.blocks}
    order = [b.block_id for b in func_blocks.blocks]
    succs: dict[str, list[str]] = {bid: [] for bid in order}
    preds: dict[str, list[str]] = {bid: [] for bid in order}
    edges: list[CFGEdge] = []

    label_to_block: dict[str, str] = {}
    for b in func_blocks.blocks:
        if b.instructions and b.instructions[0].op == "LABEL":
            label_to_block[str(b.instructions[0].arg1)] = b.block_id

    def add_edge(src: str, dst: str, kind: str) -> None:
        if dst not in succs[src]:
            succs[src].append(dst)
        if src not in preds[dst]:
            preds[dst].append(src)
        edges.append(CFGEdge(src, dst, kind))

    for i, b in enumerate(func_blocks.blocks):
        if not b.instructions:
            if i + 1 < len(order):
                add_edge(b.block_id, order[i + 1], "fallthrough")
            continue

        last = b.instructions[-1]
        if last.op == "GOTO":
            target = label_to_block.get(str(last.arg1))
            if target is not None:
                add_edge(b.block_id, target, "jump")
        elif last.op == "IF_TRUE":
            target = label_to_block.get(str(last.arg2))
            if target is not None:
                add_edge(b.block_id, target, "branch_true")
            if i + 1 < len(order):
                add_edge(b.block_id, order[i + 1], "branch_false")
        elif last.op == "IF_FALSE":
            if i + 1 < len(order):
                add_edge(b.block_id, order[i + 1], "branch_true")
            target = label_to_block.get(str(last.arg2))
            if target is not None:
                add_edge(b.block_id, target, "branch_false")
        elif last.op == "RETURN":
            pass
        else:
            if i + 1 < len(order):
                add_edge(b.block_id, order[i + 1], "fallthrough")

    dominators = _compute_dominators(order, preds)
    back_edges = [
        (edge.src, edge.dst)
        for edge in edges
        if edge.dst in dominators.get(edge.src, set())
    ]

    return ControlFlowGraph(
        function_name=func_blocks.function_name,
        blocks=blocks,
        block_order=order,
        edges=edges,
        successors=succs,
        predecessors=preds,
        dominators=dominators,
        back_edges=back_edges,
    )


def _compute_dominators(
    order: list[str], preds: dict[str, list[str]]
) -> dict[str, set[str]]:
    if not order:
        return {}
    all_nodes = set(order)
    entry = order[0]
    dom: dict[str, set[str]] = {
        b: ({entry} if b == entry else set(all_nodes)) for b in order
    }
    changed = True
    while changed:
        changed = False
        for b in order[1:]:
            p_list = preds.get(b, [])
            if not p_list:
                new_dom = {b}
            else:
                new_dom = set.intersection(*(dom[p] for p in p_list)) | {b}
            if new_dom != dom[b]:
                dom[b] = new_dom
                changed = True
    return dom


def build_program_cfgs(tac_program: TACProgram) -> dict[str, ControlFlowGraph]:
    """Build a CFG for every function in a TACProgram."""
    return {
        fb.function_name: build_cfg(fb) for fb in partition_program(tac_program)
    }
