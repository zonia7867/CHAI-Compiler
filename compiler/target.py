"""Target instruction set, linear-scan register allocator, and TAC-to-target generator."""

from __future__ import annotations

from dataclasses import dataclass, field

from compiler.basic_blocks import split_functions
from compiler.errors import ChaiError
from compiler.tac import TACInstruction, TACProgram

INSTRUCTION_COSTS: dict[str, int] = {
    "LABEL": 0,
    "FUNC": 0,
    "HALT": 0,
    "MOV": 1,
    "LOADI": 1,
    "ADD": 1,
    "SUB": 1,
    "MUL": 3,
    "DIV": 3,
    "MOD": 3,
    "NEG": 1,
    "WIDEN": 1,
    "CMP": 1,
    "AND": 1,
    "OR": 1,
    "NOT": 1,
    "JMP": 1,
    "JMP_TRUE": 1,
    "JMP_FALSE": 1,
    "PUSH": 1,
    "POP": 1,
    "LOAD": 2,
    "STORE": 2,
    "ALLOC_ARR": 3,
    "ARRAY_LOAD": 2,
    "ARRAY_STORE": 2,
    "CALL": 3,
    "RET": 3,
    "READ": 5,
    "PRINT": 5,
    "PRINT_NL": 5,
}

BINARY_TAC_TO_TARGET: dict[str, str] = {
    "+": "ADD",
    "-": "SUB",
    "*": "MUL",
    "/": "DIV",
    "%": "MOD",
}

CMP_OPS: frozenset[str] = frozenset({"==", "!=", "<", "<=", ">", ">="})


class TargetGenerationError(ChaiError):
    """Raised when an unsupported TAC instruction is encountered during target generation."""

    phase = "TargetGen"


@dataclass(frozen=True)
class TargetInstruction:
    """Single instruction in CHAI's custom register-based virtual machine ISA."""

    opcode: str
    args: tuple[object, ...] = ()

    @property
    def estimated_cost(self) -> int:
        return INSTRUCTION_COSTS.get(self.opcode, 1)

    def format(self) -> str:
        if self.opcode in ("LABEL", "FUNC"):
            return f"{self.opcode} {self.args[0]}:"
        if not self.args:
            return f"  {self.opcode}"
        formatted_args = ", ".join(_fmt_arg(a) for a in self.args)
        return f"  {self.opcode} {formatted_args}"

    def __str__(self) -> str:
        return self.format()


def _fmt_arg(val: object) -> str:
    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"
    if isinstance(val, str):
        return val
    return repr(val)


@dataclass(frozen=True)
class LiveInterval:
    """Live range [start, end] of a variable or temporary within a function."""

    var: str
    start: int
    end: int


@dataclass
class FunctionAllocation:
    """Linear-scan register allocation result for a single function."""

    function_name: str
    intervals: list[LiveInterval]
    reg_map: dict[str, str]
    spill_map: dict[str, str]


@dataclass
class TargetProgram:
    """Complete target program with allocation metadata and estimated cost."""

    instructions: list[TargetInstruction] = field(default_factory=list)
    allocations: dict[str, FunctionAllocation] = field(default_factory=dict)

    @property
    def estimated_cost(self) -> int:
        return sum(instr.estimated_cost for instr in self.instructions)

    def format(self) -> str:
        return "\n".join(instr.format() for instr in self.instructions)


def _is_const_operand(val: object) -> bool:
    if isinstance(val, (bool, int, float)):
        return True
    if isinstance(val, str) and len(val) >= 2:
        if (val.startswith('"') and val.endswith('"')) or (
            val.startswith("'") and val.endswith("'")
        ):
            return True
    return False


def _decode_const(val: object) -> object:
    if isinstance(val, (bool, int, float)):
        return val
    if isinstance(val, str):
        if val.startswith('"') and val.endswith('"'):
            return bytes(val[1:-1], "utf-8").decode("unicode_escape")
        if val.startswith("'") and val.endswith("'"):
            return bytes(val[1:-1], "utf-8").decode("unicode_escape")
    return val


def _is_var_operand(val: object) -> bool:
    return isinstance(val, str) and not _is_const_operand(val)


def _compute_live_intervals(
    header: list[TACInstruction], body: list[TACInstruction]
) -> list[LiveInterval]:
    """Compute [start, end] live intervals for all scalar variables/temps in a function."""
    all_instrs = list(header) + list(body)
    first_seen: dict[str, int] = {}
    last_seen: dict[str, int] = {}
    array_names: set[str] = {i.result for i in all_instrs if i.op == "ALLOC_ARR" and i.result}

    label_positions: dict[str, int] = {}
    for idx, instr in enumerate(all_instrs):
        if instr.op == "LABEL":
            label_positions[str(instr.arg1)] = idx

    def touch(var: object, idx: int) -> None:
        if not _is_var_operand(var):
            return
        name = str(var)
        if name in array_names:
            return
        if name not in first_seen:
            first_seen[name] = idx
        last_seen[name] = max(last_seen.get(name, idx), idx)

    for idx, instr in enumerate(all_instrs):
        if instr.op == "PARAM_DEF":
            touch(instr.arg1, idx)
        elif instr.op in ("IF_TRUE", "IF_FALSE"):
            touch(instr.arg1, idx)
        elif instr.op == "ARRAY_LOAD":
            touch(instr.arg2, idx)
            touch(instr.result, idx)
        elif instr.op == "ARRAY_STORE":
            touch(instr.arg1, idx)
            touch(instr.arg2, idx)
        elif instr.op == "READ":
            touch(instr.result, idx)
        elif instr.op == "CALL":
            touch(instr.result, idx)
        elif instr.op not in ("LABEL", "GOTO", "FUNC_BEGIN", "FUNC_END", "WRITE_NL", "ALLOC_ARR"):
            touch(instr.arg1, idx)
            touch(instr.arg2, idx)
            touch(instr.result, idx)

    # Extend intervals across backward loop jumps so loop-carried variables stay live
    for idx, instr in enumerate(all_instrs):
        target_label: str | None = None
        if instr.op == "GOTO":
            target_label = str(instr.arg1)
        elif instr.op in ("IF_TRUE", "IF_FALSE"):
            target_label = str(instr.arg2)
        if target_label and target_label in label_positions:
            target_idx = label_positions[target_label]
            if target_idx < idx:
                for var in list(first_seen.keys()):
                    if first_seen[var] <= idx and last_seen[var] >= target_idx:
                        last_seen[var] = max(last_seen[var], idx)

    intervals = [LiveInterval(v, first_seen[v], last_seen[v]) for v in first_seen]
    intervals.sort(key=lambda iv: (iv.start, iv.end, iv.var))
    return intervals


def linear_scan_allocate(
    function_name: str,
    header: list[TACInstruction],
    body: list[TACInstruction],
    num_registers: int = 6,
) -> FunctionAllocation:
    """Poletto & Sarkar linear-scan register allocator with spilling to VM frame memory."""
    intervals = _compute_live_intervals(header, body)
    free_regs = [f"R{i}" for i in range(num_registers)]
    active: list[tuple[LiveInterval, str]] = []
    reg_map: dict[str, str] = {}
    spill_map: dict[str, str] = {}
    spill_counter = 0

    def next_spill_slot(var_name: str) -> str:
        nonlocal spill_counter
        spill_counter += 1
        return f"mem_{var_name}_{spill_counter}"

    for iv in intervals:
        # Expire finished intervals
        still_active: list[tuple[LiveInterval, str]] = []
        for act_iv, act_reg in active:
            if act_iv.end < iv.start:
                free_regs.append(act_reg)
            else:
                still_active.append((act_iv, act_reg))
        active = still_active
        free_regs.sort(key=lambda r: int(r[1:]))

        if free_regs:
            reg = free_regs.pop(0)
            reg_map[iv.var] = reg
            active.append((iv, reg))
            active.sort(key=lambda pair: pair[0].end)
        else:
            # Spill the interval ending furthest in the future
            active.sort(key=lambda pair: pair[0].end)
            if active and active[-1][0].end > iv.end:
                spill_iv, freed_reg = active.pop()
                del reg_map[spill_iv.var]
                spill_map[spill_iv.var] = next_spill_slot(spill_iv.var)
                reg_map[iv.var] = freed_reg
                active.append((iv, freed_reg))
                active.sort(key=lambda pair: pair[0].end)
            else:
                spill_map[iv.var] = next_spill_slot(iv.var)

    return FunctionAllocation(function_name, intervals, reg_map, spill_map)


class TargetGenerator:
    """Translates a CHAI TACProgram into custom register-based VM instructions."""

    SCRATCH_A = "R6"
    SCRATCH_B = "R7"
    SCRATCH_RES = "R7"

    def __init__(self, num_registers: int = 6) -> None:
        if num_registers < 1 or num_registers > 6:
            raise ValueError("num_registers must be between 1 and 6 (R6, R7 are reserved scratch).")
        self.num_registers = num_registers

    def generate(self, tac_program: TACProgram) -> TargetProgram:
        """Generate target VM instructions for all functions in tac_program."""
        target_instrs: list[TargetInstruction] = [
            TargetInstruction("CALL", ("Main", 0)),
            TargetInstruction("HALT"),
        ]
        allocations: dict[str, FunctionAllocation] = {}

        for func_name, header, body, _footer in split_functions(tac_program):
            alloc = linear_scan_allocate(func_name, header, body, self.num_registers)
            allocations[func_name] = alloc
            target_instrs.extend(self._emit_function(func_name, header, body, alloc))

        return TargetProgram(target_instrs, allocations)

    def _emit_function(
        self,
        func_name: str,
        header: list[TACInstruction],
        body: list[TACInstruction],
        alloc: FunctionAllocation,
    ) -> list[TargetInstruction]:
        out: list[TargetInstruction] = [TargetInstruction("FUNC", (func_name,))]

        def load_operand(val: object, scratch: str) -> str:
            if _is_const_operand(val):
                out.append(TargetInstruction("LOADI", (scratch, _decode_const(val))))
                return scratch
            name = str(val)
            if name in alloc.reg_map:
                return alloc.reg_map[name]
            slot = alloc.spill_map[name]
            out.append(TargetInstruction("LOAD", (scratch, slot)))
            return scratch

        def dest_register(var_name: str) -> tuple[str, str | None]:
            if var_name in alloc.reg_map:
                return alloc.reg_map[var_name], None
            return self.SCRATCH_RES, alloc.spill_map[var_name]

        def commit_dest(reg: str, spill_slot: str | None) -> None:
            if spill_slot is not None:
                out.append(TargetInstruction("STORE", (spill_slot, reg)))

        # Pop parameters in reverse push order? Wait: callers PUSH args left-to-right,
        # so popping in reverse order binds the last arg to the last PARAM_DEF!
        param_defs = [h for h in header if h.op == "PARAM_DEF"]
        for p_instr in reversed(param_defs):
            p_name = str(p_instr.arg1)
            dst_reg, spill_slot = dest_register(p_name)
            out.append(TargetInstruction("POP", (dst_reg,)))
            commit_dest(dst_reg, spill_slot)

        for instr in body:
            op = instr.op

            if op == "LABEL":
                out.append(TargetInstruction("LABEL", (f"{func_name}__{instr.arg1}",)))
            elif op == "GOTO":
                out.append(TargetInstruction("JMP", (f"{func_name}__{instr.arg1}",)))
            elif op == "IF_TRUE":
                r_cond = load_operand(instr.arg1, self.SCRATCH_A)
                out.append(TargetInstruction("JMP_TRUE", (r_cond, f"{func_name}__{instr.arg2}")))
            elif op == "IF_FALSE":
                r_cond = load_operand(instr.arg1, self.SCRATCH_A)
                out.append(TargetInstruction("JMP_FALSE", (r_cond, f"{func_name}__{instr.arg2}")))
            elif op == "ASSIGN":
                assert instr.result is not None
                dst_reg, spill_slot = dest_register(instr.result)
                if _is_const_operand(instr.arg1):
                    out.append(TargetInstruction("LOADI", (dst_reg, _decode_const(instr.arg1))))
                else:
                    src_reg = load_operand(instr.arg1, self.SCRATCH_A)
                    if src_reg != dst_reg:
                        out.append(TargetInstruction("MOV", (dst_reg, src_reg)))
                commit_dest(dst_reg, spill_slot)
            elif op in BINARY_TAC_TO_TARGET:
                assert instr.result is not None
                r1 = load_operand(instr.arg1, self.SCRATCH_A)
                r2 = load_operand(instr.arg2, self.SCRATCH_B)
                dst_reg, spill_slot = dest_register(instr.result)
                out.append(TargetInstruction(BINARY_TAC_TO_TARGET[op], (dst_reg, r1, r2)))
                commit_dest(dst_reg, spill_slot)
            elif op in CMP_OPS:
                assert instr.result is not None
                r1 = load_operand(instr.arg1, self.SCRATCH_A)
                r2 = load_operand(instr.arg2, self.SCRATCH_B)
                dst_reg, spill_slot = dest_register(instr.result)
                out.append(TargetInstruction("CMP", (op, dst_reg, r1, r2)))
                commit_dest(dst_reg, spill_slot)
            elif op == "AND":
                assert instr.result is not None
                r1 = load_operand(instr.arg1, self.SCRATCH_A)
                r2 = load_operand(instr.arg2, self.SCRATCH_B)
                dst_reg, spill_slot = dest_register(instr.result)
                out.append(TargetInstruction("AND", (dst_reg, r1, r2)))
                commit_dest(dst_reg, spill_slot)
            elif op == "OR":
                assert instr.result is not None
                r1 = load_operand(instr.arg1, self.SCRATCH_A)
                r2 = load_operand(instr.arg2, self.SCRATCH_B)
                dst_reg, spill_slot = dest_register(instr.result)
                out.append(TargetInstruction("OR", (dst_reg, r1, r2)))
                commit_dest(dst_reg, spill_slot)
            elif op == "NOT":
                assert instr.result is not None
                r1 = load_operand(instr.arg1, self.SCRATCH_A)
                dst_reg, spill_slot = dest_register(instr.result)
                out.append(TargetInstruction("NOT", (dst_reg, r1)))
                commit_dest(dst_reg, spill_slot)
            elif op == "UNARY -":
                assert instr.result is not None
                r1 = load_operand(instr.arg1, self.SCRATCH_A)
                dst_reg, spill_slot = dest_register(instr.result)
                out.append(TargetInstruction("NEG", (dst_reg, r1)))
                commit_dest(dst_reg, spill_slot)
            elif op == "UNARY +":
                assert instr.result is not None
                r1 = load_operand(instr.arg1, self.SCRATCH_A)
                dst_reg, spill_slot = dest_register(instr.result)
                if r1 != dst_reg:
                    out.append(TargetInstruction("MOV", (dst_reg, r1)))
                commit_dest(dst_reg, spill_slot)
            elif op == "WIDEN":
                assert instr.result is not None
                r1 = load_operand(instr.arg1, self.SCRATCH_A)
                dst_reg, spill_slot = dest_register(instr.result)
                out.append(TargetInstruction("WIDEN", (dst_reg, r1)))
                commit_dest(dst_reg, spill_slot)
            elif op == "ALLOC_ARR":
                assert instr.result is not None
                out.append(TargetInstruction("ALLOC_ARR", (instr.result, instr.arg1, instr.arg2)))
            elif op == "ARRAY_LOAD":
                assert instr.result is not None
                r_idx = load_operand(instr.arg2, self.SCRATCH_A)
                dst_reg, spill_slot = dest_register(instr.result)
                out.append(TargetInstruction("ARRAY_LOAD", (dst_reg, instr.arg1, r_idx)))
                commit_dest(dst_reg, spill_slot)
            elif op == "ARRAY_STORE":
                assert instr.result is not None
                r_idx = load_operand(instr.arg1, self.SCRATCH_A)
                r_val = load_operand(instr.arg2, self.SCRATCH_B)
                out.append(TargetInstruction("ARRAY_STORE", (instr.result, r_idx, r_val)))
            elif op == "PARAM":
                r_arg = load_operand(instr.arg1, self.SCRATCH_A)
                out.append(TargetInstruction("PUSH", (r_arg,)))
            elif op == "CALL":
                if instr.result is not None:
                    dst_reg, spill_slot = dest_register(instr.result)
                    out.append(TargetInstruction("CALL", (instr.arg1, instr.arg2, dst_reg)))
                    commit_dest(dst_reg, spill_slot)
                else:
                    out.append(TargetInstruction("CALL", (instr.arg1, instr.arg2)))
            elif op == "RETURN":
                if instr.arg1 is not None:
                    r_ret = load_operand(instr.arg1, self.SCRATCH_A)
                    out.append(TargetInstruction("RET", (r_ret,)))
                else:
                    out.append(TargetInstruction("RET", ()))
            elif op == "READ":
                assert instr.result is not None
                dst_reg, spill_slot = dest_register(instr.result)
                out.append(TargetInstruction("READ", (dst_reg, instr.arg1)))
                commit_dest(dst_reg, spill_slot)
            elif op == "WRITE":
                r_val = load_operand(instr.arg1, self.SCRATCH_A)
                out.append(TargetInstruction("PRINT", (r_val,)))
            elif op == "WRITE_NL":
                out.append(TargetInstruction("PRINT_NL", ()))
            else:
                raise TargetGenerationError(f"Unsupported TAC instruction opcode: {op!r}")

        return out
