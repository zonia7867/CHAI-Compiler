# Phase 6: Code Optimization

This document describes CHAI's basic-block partitioning (`compiler/basic_blocks.py`), Control-Flow Graph (`compiler/cfg.py`), and independently switchable TAC optimization passes (`compiler/optimizer.py`).

---

## 1. Basic Blocks (`compiler/basic_blocks.py`)

`partition_program(tac_program)` splits each function (`FUNC_BEGIN` … `FUNC_END`) into `BasicBlock`s using the standard leader algorithm:

1. The first instruction of the function body is a leader.
2. Every `LABEL` target instruction is a leader.
3. Every instruction immediately following a jump (`GOTO`, `IF_TRUE`, `IF_FALSE`) or `RETURN` is a leader.

---

## 2. Control-Flow Graph (`compiler/cfg.py`)

`build_cfg(func_blocks)` builds a per-function `ControlFlowGraph` with:

- **Directed Edges (`CFGEdge`):** `fallthrough`, `jump`, `branch_true`, and `branch_false`.
- **Dominators & Loop Back-Edges:** Iterative dataflow dominator computation identifies back-edges `tail -> header` where `header ∈ dom[tail]`, and `natural_loop(tail, header)` computes the loop's basic-block set.
- **Visualization:** `format_cfg()` (text) and `to_mermaid()` (Mermaid `flowchart TD` marking loop back-edges with `(loop)`).

---

## 3. Switchable Optimization Passes (`compiler/optimizer.py`)

`OptimizationManager` runs any user-selected subset of the 8 passes without mutating the input `TACProgram`, returning an `OptimizationReport` with `original_tac`, `optimized_tac`, `passes_run`, `original_count`, `optimized_count`, per-pass counts, and CFGs.

| Pass Name | Scope | Transformation & Safety Guarantee |
| :--- | :--- | :--- |
| `constant_folding` | Instruction | Folds constant arithmetic, `TEXT + TEXT`, comparisons, unary ops, `WIDEN`, and constant `IF_TRUE`/`IF_FALSE` branches. Skips division/modulo by zero; preserves CHAI truncating integer division. |
| `local_constant_propagation` | Basic Block | Substitutes known constant variables within a block until redefined. |
| `global_constant_propagation` | Function CFG | Forward dataflow analysis over lattice `{UNDEF, CONST(v), NAC}`. Only propagates constants agreed upon across all incoming CFG paths (e.g., `IF`/`OTHERWISE` merges differing values to `NAC`). |
| `copy_propagation` | Basic Block | Replaces uses of `x` with `y` after `x = y` until either `x` or `y` is redefined. |
| `cse` | Basic Block | Uses Phase 4 `BasicBlockDAG` to replace repeated pure expressions (including commutative `+`, `*`, `==`, `!=`) with `ASSIGN` from the live holder variable; invalidates on reassignment. |
| `loop_invariant_code_motion` | Natural Loop | Hoists pure loop-invariant instructions into a preheader before the loop's `LABEL` only when the loop header has a single fall-through entry edge, the target is defined once in the loop, and hoisting cannot clobber a variable live outside a 0-trip loop. |
| `dead_code_elimination` | Function CFG | Removes unreachable blocks and pure definitions whose `result` is not live in backward CFG liveness analysis. Strictly preserves `WRITE`, `WRITE_NL`, `READ`, `CALL`, `PARAM`, `RETURN`, `ALLOC_ARR`, `ARRAY_STORE`, and control flow. |
| `peephole_vm_cleanup` | Function | Target-aware cleanup for the register VM: removes self-moves (`x = x`), removes `GOTO L` immediately followed by `LABEL L:`, and fuses single-use temporary moves (`t1 = a + b; sum = t1` → `sum = a + b`). |

---

## 4. Limitations & Honest Scope

- **No Runtime Speedup Claims:** Because the custom register-based VM is implemented in Phase 7, only structural/instruction-count reductions and semantic-safety invariants are verified in Phase 6; runtime execution equivalence and instruction-step counts will be measured in Phase 7.
- **Conservative LICM:** Loops with multiple external entry edges or non-fall-through header predecessors are left unhoisted rather than rewriting jump targets unsafely.
- **Intra-Procedural Scope:** Global constant propagation and DCE operate per-function; inter-procedural constant propagation is not implemented.
