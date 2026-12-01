"""Custom register-based Virtual Machine executing CHAI target instructions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from compiler.errors import VMRuntimeError
from compiler.target import TargetInstruction, TargetProgram

DEFAULT_VALUES: dict[str, Any] = {
    "WHOLE": 0,
    "DECIMAL": 0.0,
    "LETTER": "\0",
    "TEXT": "",
    "BOOLEAN": False,
}


@dataclass
class CallFrame:
    """Activation record for a single function invocation on the VM call stack."""

    function_name: str
    return_pc: int
    saved_registers: dict[str, Any]
    ret_dest_reg: str | None = None
    memory: dict[str, Any] = field(default_factory=dict)
    arrays: dict[str, list[Any]] = field(default_factory=dict)


@dataclass
class VMTraceEntry:
    """Single executed instruction snapshot for GUI/debugging trace inspection."""

    step: int
    pc: int
    function_name: str
    instruction: str


@dataclass
class VMResult:
    """Result of executing a TargetProgram on the VirtualMachine."""

    output_lines: list[str]
    steps_executed: int
    halted: bool
    trace: list[VMTraceEntry] = field(default_factory=list)

    @property
    def output(self) -> str:
        return "\n".join(self.output_lines)


class VirtualMachine:
    """Executes compiled CHAI TargetProgram instructions without eval() or exec()."""

    def __init__(
        self,
        max_steps: int = 1_000_000,
        input_provider: Callable[[], str] | None = None,
        output_consumer: Callable[[str], None] | None = None,
    ) -> None:
        self.max_steps = max_steps
        self.input_provider = input_provider
        self.output_consumer = output_consumer

    def run(
        self,
        target_program: TargetProgram,
        inputs: list[str] | None = None,
        record_trace: bool = False,
        max_trace_entries: int = 500,
    ) -> VMResult:
        """Execute target_program from pc=0 until HALT."""
        instrs = target_program.instructions
        labels: dict[str, int] = {}
        for idx, instr in enumerate(instrs):
            if instr.opcode in ("LABEL", "FUNC"):
                labels[str(instr.args[0])] = idx

        registers: dict[str, Any] = {f"R{i}": 0 for i in range(8)}
        operand_stack: list[Any] = []
        call_stack: list[CallFrame] = [
            CallFrame(function_name="__boot__", return_pc=-1, saved_registers={})
        ]
        output_lines: list[str] = []
        line_buf: list[str] = []
        trace: list[VMTraceEntry] = []
        pc = 0
        steps = 0

        input_iter = iter(inputs) if inputs is not None else None

        def read_raw_input() -> str:
            if input_iter is not None:
                try:
                    return next(input_iter)
                except StopIteration as exc:
                    raise VMRuntimeError("No more input values available for TAKE") from exc
            if self.input_provider is not None:
                return self.input_provider()
            return input()

        def flush_line() -> None:
            text = "".join(line_buf)
            line_buf.clear()
            output_lines.append(text)
            if self.output_consumer is not None:
                self.output_consumer(text)

        while pc < len(instrs):
            steps += 1
            if steps > self.max_steps:
                raise VMRuntimeError(
                    f"Execution exceeded maximum step limit ({self.max_steps})"
                )

            instr = instrs[pc]
            op = instr.opcode
            args = instr.args
            frame = call_stack[-1]

            if record_trace and len(trace) < max_trace_entries and op not in ("LABEL", "FUNC"):
                trace.append(
                    VMTraceEntry(
                        step=steps,
                        pc=pc,
                        function_name=frame.function_name,
                        instruction=instr.format().strip(),
                    )
                )

            if op in ("LABEL", "FUNC"):
                pc += 1
                continue

            if op == "HALT":
                if line_buf:
                    flush_line()
                return VMResult(
                    output_lines=output_lines,
                    steps_executed=steps,
                    halted=True,
                    trace=trace,
                )

            if op == "LOADI":
                registers[str(args[0])] = args[1]
                pc += 1
            elif op == "LOAD":
                slot = str(args[1])
                if slot not in frame.memory:
                    raise VMRuntimeError(f"Read from uninitialized memory slot {slot!r}")
                registers[str(args[0])] = frame.memory[slot]
                pc += 1
            elif op == "STORE":
                frame.memory[str(args[0])] = registers[str(args[1])]
                pc += 1
            elif op == "MOV":
                registers[str(args[0])] = registers[str(args[1])]
                pc += 1
            elif op in ("ADD", "SUB", "MUL", "DIV", "MOD"):
                dst, r1, r2 = str(args[0]), str(args[1]), str(args[2])
                registers[dst] = self._exec_arith(op, registers[r1], registers[r2])
                pc += 1
            elif op == "NEG":
                registers[str(args[0])] = -registers[str(args[1])]
                pc += 1
            elif op == "WIDEN":
                registers[str(args[0])] = float(registers[str(args[1])])
                pc += 1
            elif op == "CMP":
                cmp_op, dst, r1, r2 = str(args[0]), str(args[1]), str(args[2]), str(args[3])
                registers[dst] = self._exec_cmp(cmp_op, registers[r1], registers[r2])
                pc += 1
            elif op == "AND":
                registers[str(args[0])] = bool(registers[str(args[1])]) and bool(
                    registers[str(args[2])]
                )
                pc += 1
            elif op == "OR":
                registers[str(args[0])] = bool(registers[str(args[1])]) or bool(
                    registers[str(args[2])]
                )
                pc += 1
            elif op == "NOT":
                registers[str(args[0])] = not bool(registers[str(args[1])])
                pc += 1
            elif op == "JMP":
                lbl = str(args[0])
                if lbl not in labels:
                    raise VMRuntimeError(f"Jump to undefined label {lbl!r}")
                pc = labels[lbl]
            elif op == "JMP_TRUE":
                lbl = str(args[1])
                if lbl not in labels:
                    raise VMRuntimeError(f"Jump to undefined label {lbl!r}")
                pc = labels[lbl] if bool(registers[str(args[0])]) else pc + 1
            elif op == "JMP_FALSE":
                lbl = str(args[1])
                if lbl not in labels:
                    raise VMRuntimeError(f"Jump to undefined label {lbl!r}")
                pc = labels[lbl] if not bool(registers[str(args[0])]) else pc + 1
            elif op == "ALLOC_ARR":
                slot, size, elem_type = str(args[0]), int(args[1]), str(args[2])
                frame.arrays[slot] = [DEFAULT_VALUES.get(elem_type, 0)] * size
                pc += 1
            elif op == "ARRAY_LOAD":
                dst, slot, r_idx = str(args[0]), str(args[1]), str(args[2])
                arr = frame.arrays.get(slot)
                if arr is None:
                    raise VMRuntimeError(f"Access to unallocated array {slot!r}")
                idx = registers[r_idx]
                if isinstance(idx, bool) or not isinstance(idx, int):
                    raise VMRuntimeError(f"Array index must be WHOLE, got {idx!r}")
                if idx < 0 or idx >= len(arr):
                    raise VMRuntimeError(
                        f"Array index {idx} out of bounds for '{slot}' (size {len(arr)})"
                    )
                registers[dst] = arr[idx]
                pc += 1
            elif op == "ARRAY_STORE":
                slot, r_idx, r_val = str(args[0]), str(args[1]), str(args[2])
                arr = frame.arrays.get(slot)
                if arr is None:
                    raise VMRuntimeError(f"Access to unallocated array {slot!r}")
                idx = registers[r_idx]
                if isinstance(idx, bool) or not isinstance(idx, int):
                    raise VMRuntimeError(f"Array index must be WHOLE, got {idx!r}")
                if idx < 0 or idx >= len(arr):
                    raise VMRuntimeError(
                        f"Array index {idx} out of bounds for '{slot}' (size {len(arr)})"
                    )
                arr[idx] = registers[r_val]
                pc += 1
            elif op == "PUSH":
                operand_stack.append(registers[str(args[0])])
                pc += 1
            elif op == "POP":
                if not operand_stack:
                    raise VMRuntimeError("POP on empty operand stack")
                registers[str(args[0])] = operand_stack.pop()
                pc += 1
            elif op == "CALL":
                target_lbl = str(args[0])
                ret_dest = str(args[2]) if len(args) > 2 else None
                if target_lbl not in labels:
                    raise VMRuntimeError(f"Call to undefined function {target_lbl!r}")
                new_frame = CallFrame(
                    function_name=target_lbl,
                    return_pc=pc + 1,
                    saved_registers=dict(registers),
                    ret_dest_reg=ret_dest,
                )
                call_stack.append(new_frame)
                registers = {f"R{i}": 0 for i in range(8)}
                pc = labels[target_lbl]
            elif op == "RET":
                if len(call_stack) <= 1:
                    raise VMRuntimeError("RET executed with empty call stack")
                ret_val = registers[str(args[0])] if args else None
                finished = call_stack.pop()
                registers = finished.saved_registers
                if finished.ret_dest_reg is not None:
                    registers[finished.ret_dest_reg] = ret_val
                pc = finished.return_pc
            elif op == "READ":
                dst, type_name = str(args[0]), str(args[1])
                raw = read_raw_input()
                registers[dst] = self._parse_input(raw, type_name)
                pc += 1
            elif op == "PRINT":
                line_buf.append(self._format_output(registers[str(args[0])]))
                pc += 1
            elif op == "PRINT_NL":
                flush_line()
                pc += 1
            else:
                raise VMRuntimeError(f"Unknown target opcode: {op!r}")

        raise VMRuntimeError("Program reached end of instructions without HALT")

    def _exec_arith(self, op: str, left: Any, right: Any) -> Any:
        if op == "ADD":
            return left + right
        if op == "SUB":
            return left - right
        if op == "MUL":
            return left * right
        if op == "DIV":
            if right == 0:
                raise VMRuntimeError("Division by zero")
            if isinstance(left, int) and isinstance(right, int) and not isinstance(left, bool):
                return int(left / right)
            return left / right
        if op == "MOD":
            if right == 0:
                raise VMRuntimeError("Modulo by zero")
            sign = -1 if left < 0 else 1
            return sign * (abs(left) % abs(right))
        raise VMRuntimeError(f"Unsupported arithmetic opcode {op!r}")

    def _exec_cmp(self, op: str, left: Any, right: Any) -> bool:
        if op == "==":
            return left == right
        if op == "!=":
            return left != right
        if op == "<":
            return left < right
        if op == "<=":
            return left <= right
        if op == ">":
            return left > right
        if op == ">=":
            return left >= right
        raise VMRuntimeError(f"Unsupported comparison operator {op!r}")

    def _parse_input(self, raw: str, type_name: str) -> Any:
        if type_name == "WHOLE":
            try:
                return int(raw.strip())
            except ValueError as exc:
                raise VMRuntimeError(f"Invalid WHOLE input {raw!r}") from exc
        if type_name == "DECIMAL":
            try:
                return float(raw.strip())
            except ValueError as exc:
                raise VMRuntimeError(f"Invalid DECIMAL input {raw!r}") from exc
        if type_name == "LETTER":
            if len(raw) != 1:
                raise VMRuntimeError(f"Invalid LETTER input {raw!r}: expected 1 character")
            return raw
        if type_name == "TEXT":
            return raw
        if type_name == "BOOLEAN":
            cleaned = raw.strip()
            if cleaned == "TRUE":
                return True
            if cleaned == "FALSE":
                return False
            raise VMRuntimeError(f"Invalid BOOLEAN input {raw!r}: expected TRUE or FALSE")
        raise VMRuntimeError(f"Unsupported TAKE type {type_name!r}")

    def _format_output(self, val: Any) -> str:
        if isinstance(val, bool):
            return "TRUE" if val else "FALSE"
        return str(val)
