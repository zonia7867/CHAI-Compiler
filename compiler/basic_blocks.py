"""Basic block partitioning for CHAI Three-Address Code (TAC)."""

from __future__ import annotations

from dataclasses import dataclass, field

from compiler.tac import TACInstruction, TACProgram

JUMP_OPS: frozenset[str] = frozenset({"GOTO", "IF_TRUE", "IF_FALSE"})
TERMINATOR_OPS: frozenset[str] = frozenset({"GOTO", "IF_TRUE", "IF_FALSE", "RETURN"})


@dataclass
class BasicBlock:
    """A maximal straight-line sequence of TAC instructions with single entry/exit."""

    block_id: str
    function_name: str
    instructions: list[TACInstruction] = field(default_factory=list)
    start_index: int = 0
    end_index: int = 0

    def format(self) -> str:
        header = f"[{self.block_id}] (func={self.function_name}, len={len(self.instructions)})"
        body = "\n".join(f"  {instr.format()}" for instr in self.instructions)
        return f"{header}\n{body}" if body else header


@dataclass
class FunctionBlocks:
    """Holds a function's header instructions and its partitioned basic blocks."""

    function_name: str
    header: list[TACInstruction]  # FUNC_BEGIN and PARAM_DEF instructions
    footer: TACInstruction        # FUNC_END instruction
    blocks: list[BasicBlock]


def split_functions(tac_program: TACProgram) -> list[tuple[str, list[TACInstruction], list[TACInstruction], TACInstruction]]:
    """Split a TACProgram into per-function (name, header, body, footer) tuples."""
    functions: list[tuple[str, list[TACInstruction], list[TACInstruction], TACInstruction]] = []
    curr_name: str | None = None
    header: list[TACInstruction] = []
    body: list[TACInstruction] = []

    for instr in tac_program.instructions:
        if instr.op == "FUNC_BEGIN":
            curr_name = str(instr.arg1)
            header = [instr]
            body = []
        elif instr.op == "PARAM_DEF" and curr_name is not None and not body:
            header.append(instr)
        elif instr.op == "FUNC_END" and curr_name is not None:
            functions.append((curr_name, header, body, instr))
            curr_name = None
            header = []
            body = []
        elif curr_name is not None:
            body.append(instr)

    return functions


def partition_function_blocks(
    function_name: str,
    header: list[TACInstruction],
    body: list[TACInstruction],
    footer: TACInstruction,
) -> FunctionBlocks:
    """Identify leaders and partition a function body into BasicBlocks."""
    if not body:
        return FunctionBlocks(function_name, list(header), footer, [])

    n = len(body)
    leaders: set[int] = {0}
    for idx, instr in enumerate(body):
        if instr.op == "LABEL":
            leaders.add(idx)
        if instr.op in TERMINATOR_OPS and idx + 1 < n:
            leaders.add(idx + 1)

    sorted_leaders = sorted(leaders)
    blocks: list[BasicBlock] = []
    for b_num, start in enumerate(sorted_leaders, start=1):
        end = sorted_leaders[b_num] if b_num < len(sorted_leaders) else n
        block_id = f"{function_name}:B{b_num}"
        blocks.append(
            BasicBlock(
                block_id=block_id,
                function_name=function_name,
                instructions=list(body[start:end]),
                start_index=start,
                end_index=end - 1,
            )
        )

    return FunctionBlocks(function_name, list(header), footer, blocks)


def partition_program(tac_program: TACProgram) -> list[FunctionBlocks]:
    """Partition every function in a TACProgram into basic blocks."""
    return [
        partition_function_blocks(name, header, body, footer)
        for name, header, body, footer in split_functions(tac_program)
    ]


def format_basic_blocks(func_blocks_list: list[FunctionBlocks]) -> str:
    """Render all basic blocks across all functions in readable text."""
    sections: list[str] = []
    for fb in func_blocks_list:
        sections.append(f"=== Function {fb.function_name} ===")
        for block in fb.blocks:
            sections.append(block.format())
    return "\n".join(sections)
