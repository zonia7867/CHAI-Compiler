# Phase 7: Target Code Generation and Virtual Machine

This document specifies CHAI's custom register-based target instruction set (`compiler/target.py`), linear-scan register allocator, abstract instruction cost model, custom Virtual Machine (`compiler/virtual_machine.py`), and CLI (`main.py`).

---

## 1. Custom Register-Based Target Instruction Set (`compiler/target.py`)

Each `TargetInstruction(opcode, args)` operates on virtual/physical registers `R0`–`R7` (`R0`–`R5` allocatable by default; `R6`–`R7` reserved as scratch registers for immediate/spill loads and destination spills), frame-local memory slots, and typed arrays.

| Opcode | Operands | Cost | Behavior |
| :--- | :--- | :---: | :--- |
| `LOADI` | `Rd, imm` | 1 | Load immediate constant `imm` into `Rd`. |
| `LOAD` | `Rd, slot` | 2 | Load scalar from frame memory `slot` into `Rd`. |
| `STORE` | `slot, Rs` | 2 | Store `Rs` into frame memory `slot`. |
| `MOV` | `Rd, Rs` | 1 | Copy `Rs` into `Rd`. |
| `ADD`, `SUB` | `Rd, Rs1, Rs2` | 1 | `Rd = Rs1 + Rs2` / `Rs1 - Rs2` (`ADD` also concatenates `TEXT`). |
| `MUL`, `DIV`, `MOD` | `Rd, Rs1, Rs2` | 3 | Arithmetic multiply, truncating/float divide, integer modulo (0-check in VM). |
| `NEG`, `WIDEN` | `Rd, Rs` | 1 | Arithmetic negation; `WHOLE` → `DECIMAL` conversion (`float(Rs)`). |
| `CMP` | `op, Rd, Rs1, Rs2` | 1 | `Rd = (Rs1 op Rs2)` for `op ∈ {==, !=, <, <=, >, >=}`. |
| `AND`, `OR`, `NOT` | `Rd, Rs1 [, Rs2]` | 1 | Boolean logical operations. |
| `FUNC` | `name` | 0 | Function entry label marker. |
| `LABEL` | `name` | 0 | Local branch target label marker. |
| `JMP` | `label` | 1 | Unconditional jump `pc = labels[label]`. |
| `JMP_TRUE`, `JMP_FALSE` | `Rs, label` | 1 | Conditional jump on `bool(Rs)`. |
| `PUSH`, `POP` | `Rs` / `Rd` | 1 | Push argument onto operand stack; pop argument into `Rd` in callee. |
| `CALL` | `label, argc [, Rd]` | 3 | Save caller frame & registers, jump to `label`, store return value in `Rd`. |
| `RET` | `[Rs]` | 3 | Restore caller frame, optionally deliver `Rs` to caller's `Rd`. |
| `ALLOC_ARR` | `slot, size, type` | 3 | Allocate zero/default-initialized array of `size` in current frame. |
| `ARRAY_LOAD` | `Rd, slot, Ridx` | 2 | Bounds-checked `Rd = arrays[slot][Ridx]`. |
| `ARRAY_STORE` | `slot, Ridx, Rval` | 2 | Bounds-checked `arrays[slot][Ridx] = Rval`. |
| `READ` | `Rd, type` | 5 | Read and validate typed user input (`TAKE`) into `Rd`. |
| `PRINT` | `Rs` | 5 | Append formatted `Rs` to current output line buffer. |
| `PRINT_NL` | — | 5 | Flush output line buffer (`SERVE` newline). |
| `HALT` | — | 0 | Terminate VM execution cleanly. |

---

## 2. Linear-Scan Register Allocation & Cost Model

- **Live Intervals (`_compute_live_intervals`):** Scans each function's TAC instructions for `[first_seen, last_seen]` of every scalar variable/temporary, extending `last_seen` across backward loop jumps so loop-carried variables remain live throughout the loop.
- **Linear Scan (`linear_scan_allocate`):** Iterates intervals in start-order over `num_registers` (default `6`, configurable `1..6` for testing spilling). When all registers are active, the interval ending furthest in the future is spilled to a frame memory slot (`mem_<var>_<k>`), and `TargetGenerator` emits `LOAD`/`STORE` via scratch `R6`/`R7`.
- **DAG & Peephole Synergy:** Phase 6 `cse` (powered by Phase 4's `BasicBlockDAG`) and `peephole_vm_cleanup` eliminate duplicate expressions and single-use temporary `MOV`s before register allocation, lowering both register pressure and `TargetProgram.estimated_cost`.
- **Cost Model:** `TargetProgram.estimated_cost` sums `INSTRUCTION_COSTS` across all generated instructions as an abstract static cost metric (not a real hardware wall-clock timing measurement).

---

## 3. Custom Register-Based Virtual Machine (`compiler/virtual_machine.py`) & CLI (`main.py`)

`VirtualMachine` executes `TargetProgram` directly without `eval()` or `exec()`:

- **Execution Model:** Starts at `pc = 0` (`CALL Main, 0` followed by `HALT`), maintains `R0`–`R7`, an operand stack (`PUSH`/`POP`), and a `CallFrame` stack storing `return_pc`, `saved_registers`, `memory`, `arrays`, and `ret_dest_reg` (enabling arbitrary recursion).
- **Runtime Safety Checks (`VMRuntimeError`):**
  - Division and modulo by zero.
  - Array index type and `0 <= idx < size` bounds checks.
  - Typed `TAKE` input validation (`WHOLE`, `DECIMAL`, `LETTER`, `TEXT`, `BOOLEAN`).
  - Undefined label/function calls, stack underflows, and `max_steps` infinite-loop guard.
- **CLI (`main.py`):**
  - `python main.py compile <file.chai> [--no-opt] [--regs N] [--show-tac] [--show-target]`
  - `python main.py run <file.chai> [--no-opt] [--regs N] [--show-tac] [--show-target]`

---

## 4. End-to-End Validation Summary

- Tested `TargetGenerator` with both `num_registers=6` and `num_registers=2` (verifying register spilling via `STORE`/`LOAD`), cost reduction on optimized vs unoptimized TAC, and `TargetGenerationError` on unsupported TAC opcodes.
- Tested `VirtualMachine` runtime errors (div/mod by zero, negative/out-of-bounds array access, invalid `TAKE` inputs, undefined function call, step limit).
- Verified identical observable output between unoptimized TAC, optimized TAC, and spilled (`num_registers=2`) builds across arithmetic/widening/short-circuiting, `CHOOSE` + all 3 loop forms, recursive/overloaded functions + arrays, and `TAKE`/`SERVE` I/O, plus CLI `run` execution.
