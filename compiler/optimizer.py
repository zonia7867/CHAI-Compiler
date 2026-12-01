"""TAC optimization passes and configurable OptimizationManager for CHAI."""

from __future__ import annotations

import copy
import re
from collections import deque
from dataclasses import dataclass, field

from compiler.basic_blocks import (
    FunctionBlocks,
    partition_function_blocks,
    partition_program,
    split_functions,
)
from compiler.cfg import ControlFlowGraph, build_cfg, build_program_cfgs
from compiler.dag import BasicBlockDAG
from compiler.tac import TACInstruction, TACProgram

PURE_BINARY_OPS: frozenset[str] = frozenset(
    {"+", "-", "*", "/", "%", "==", "!=", "<", "<=", ">", ">="}
)
PURE_UNARY_OPS: frozenset[str] = frozenset({"UNARY -", "UNARY +", "NOT", "WIDEN"})
PURE_DEF_OPS: frozenset[str] = PURE_BINARY_OPS | PURE_UNARY_OPS | frozenset({"ASSIGN", "ARRAY_LOAD"})
SIDE_EFFECT_OPS: frozenset[str] = frozenset(
    {
        "WRITE",
        "WRITE_NL",
        "READ",
        "CALL",
        "PARAM",
        "RETURN",
        "GOTO",
        "IF_TRUE",
        "IF_FALSE",
        "LABEL",
        "FUNC_BEGIN",
        "FUNC_END",
        "PARAM_DEF",
        "ALLOC_ARR",
        "ARRAY_STORE",
    }
)

ALL_PASSES: tuple[str, ...] = (
    "constant_folding",
    "local_constant_propagation",
    "global_constant_propagation",
    "copy_propagation",
    "cse",
    "loop_invariant_code_motion",
    "dead_code_elimination",
    "peephole_vm_cleanup",
)

TEMP_RE = re.compile(r"^t\d+$")


def _is_const(val: object) -> bool:
    if isinstance(val, (bool, int, float)):
        return True
    if isinstance(val, str) and len(val) >= 2:
        if (val.startswith('"') and val.endswith('"')) or (
            val.startswith("'") and val.endswith("'")
        ):
            return True
    return False


def _is_var(val: object) -> bool:
    return isinstance(val, str) and not _is_const(val)


def _instr_uses(instr: TACInstruction) -> set[str]:
    uses: set[str] = set()
    if instr.op in ("LABEL", "GOTO", "FUNC_BEGIN", "FUNC_END", "PARAM_DEF", "WRITE_NL", "ALLOC_ARR"):
        return uses
    if instr.op == "READ":
        return uses
    if instr.op in ("IF_TRUE", "IF_FALSE"):
        if _is_var(instr.arg1):
            uses.add(str(instr.arg1))
        return uses
    if instr.op == "CALL":
        return uses
    if instr.op == "ARRAY_LOAD":
        if _is_var(instr.arg2):
            uses.add(str(instr.arg2))
        return uses
    if instr.op == "ARRAY_STORE":
        if _is_var(instr.arg1):
            uses.add(str(instr.arg1))
        if _is_var(instr.arg2):
            uses.add(str(instr.arg2))
        return uses
    if _is_var(instr.arg1):
        uses.add(str(instr.arg1))
    if _is_var(instr.arg2):
        uses.add(str(instr.arg2))
    return uses


def _instr_def(instr: TACInstruction) -> str | None:
    if instr.op in (
        "ASSIGN",
        "WIDEN",
        "READ",
        "CALL",
        "ARRAY_LOAD",
        *PURE_BINARY_OPS,
        "UNARY -",
        "UNARY +",
        "NOT",
    ):
        return instr.result
    return None


def _rebuild_program(func_blocks: list[FunctionBlocks]) -> TACProgram:
    instrs: list[TACInstruction] = []
    for fb in func_blocks:
        instrs.extend(fb.header)
        for block in fb.blocks:
            instrs.extend(block.instructions)
        instrs.append(fb.footer)
    return TACProgram(instrs)


def _repartition(tac_program: TACProgram) -> list[FunctionBlocks]:
    return partition_program(tac_program)


# ---------------------------------------------------------------------------
# Individual Switchable Passes
# ---------------------------------------------------------------------------


def pass_constant_folding(tac_program: TACProgram) -> TACProgram:
    """Fold constant arithmetic, relational, unary, widening, and constant branches."""
    new_instrs: list[TACInstruction] = []
    for instr in tac_program.instructions:
        op = instr.op
        a1, a2, res = instr.arg1, instr.arg2, instr.result

        if op == "IF_FALSE" and isinstance(a1, bool):
            if not a1:
                new_instrs.append(TACInstruction("GOTO", arg1=a2))
            continue

        if op == "IF_TRUE" and isinstance(a1, bool):
            if a1:
                new_instrs.append(TACInstruction("GOTO", arg1=a2))
            continue

        if op == "WIDEN" and _is_const(a1) and not isinstance(a1, bool) and isinstance(a1, (int, float)):
            new_instrs.append(TACInstruction("ASSIGN", arg1=float(a1), result=res))
            continue

        if op == "UNARY -" and _is_const(a1) and not isinstance(a1, bool) and isinstance(a1, (int, float)):
            new_instrs.append(TACInstruction("ASSIGN", arg1=-a1, result=res))
            continue

        if op == "UNARY +" and _is_const(a1) and not isinstance(a1, bool) and isinstance(a1, (int, float)):
            new_instrs.append(TACInstruction("ASSIGN", arg1=+a1, result=res))
            continue

        if op == "NOT" and isinstance(a1, bool):
            new_instrs.append(TACInstruction("ASSIGN", arg1=not a1, result=res))
            continue

        if op in PURE_BINARY_OPS and _is_const(a1) and _is_const(a2):
            folded = _fold_binary(op, a1, a2)
            if folded is not _NO_FOLD:
                new_instrs.append(TACInstruction("ASSIGN", arg1=folded, result=res))
                continue

        new_instrs.append(copy.copy(instr))
    return TACProgram(new_instrs)


_NO_FOLD = object()


def _fold_binary(op: str, a1: object, a2: object) -> object:
    if (
        op == "+"
        and isinstance(a1, str)
        and isinstance(a2, str)
        and a1.startswith('"')
        and a2.startswith('"')
    ):
        return f'"{a1[1:-1]}{a2[1:-1]}"'

    if op in ("==", "!="):
        if type(a1) is bool or type(a2) is bool:
            if type(a1) is bool and type(a2) is bool:
                return (a1 == a2) if op == "==" else (a1 != a2)
            return _NO_FOLD
        return (a1 == a2) if op == "==" else (a1 != a2)

    if isinstance(a1, bool) or isinstance(a2, bool):
        return _NO_FOLD
    if not isinstance(a1, (int, float)) or not isinstance(a2, (int, float)):
        return _NO_FOLD

    if op == "+":
        return a1 + a2
    if op == "-":
        return a1 - a2
    if op == "*":
        return a1 * a2
    if op == "/":
        if a2 == 0:
            return _NO_FOLD
        if isinstance(a1, int) and isinstance(a2, int):
            return int(a1 / a2)  # truncate toward zero per CHAI spec
        return a1 / a2
    if op == "%":
        if a2 == 0 or not (isinstance(a1, int) and isinstance(a2, int)):
            return _NO_FOLD
        sign = -1 if a1 < 0 else 1
        return sign * (abs(a1) % abs(a2))
    if op == "<":
        return a1 < a2
    if op == "<=":
        return a1 <= a2
    if op == ">":
        return a1 > a2
    if op == ">=":
        return a1 >= a2
    return _NO_FOLD


def _substitute_uses(instr: TACInstruction, mapping: dict[str, object]) -> TACInstruction:
    new_i = copy.copy(instr)
    if new_i.op in ("LABEL", "GOTO", "FUNC_BEGIN", "FUNC_END", "PARAM_DEF", "WRITE_NL", "ALLOC_ARR", "READ", "CALL"):
        return new_i
    if new_i.op in ("IF_TRUE", "IF_FALSE"):
        if _is_var(new_i.arg1) and str(new_i.arg1) in mapping:
            new_i.arg1 = mapping[str(new_i.arg1)]
        return new_i
    if new_i.op == "ARRAY_LOAD":
        if _is_var(new_i.arg2) and str(new_i.arg2) in mapping:
            new_i.arg2 = mapping[str(new_i.arg2)]
        return new_i
    if new_i.op == "ARRAY_STORE":
        if _is_var(new_i.arg1) and str(new_i.arg1) in mapping:
            new_i.arg1 = mapping[str(new_i.arg1)]
        if _is_var(new_i.arg2) and str(new_i.arg2) in mapping:
            new_i.arg2 = mapping[str(new_i.arg2)]
        return new_i
    if _is_var(new_i.arg1) and str(new_i.arg1) in mapping:
        new_i.arg1 = mapping[str(new_i.arg1)]
    if _is_var(new_i.arg2) and str(new_i.arg2) in mapping:
        new_i.arg2 = mapping[str(new_i.arg2)]
    return new_i


def pass_local_constant_propagation(tac_program: TACProgram) -> TACProgram:
    """Propagate known constants within each basic block."""
    func_blocks = _repartition(tac_program)
    for fb in func_blocks:
        for block in fb.blocks:
            consts: dict[str, object] = {}
            updated: list[TACInstruction] = []
            for instr in block.instructions:
                sub = _substitute_uses(instr, consts)
                def_var = _instr_def(sub)
                if def_var is not None:
                    if sub.op == "ASSIGN" and _is_const(sub.arg1):
                        consts[def_var] = sub.arg1
                    else:
                        consts.pop(def_var, None)
                updated.append(sub)
            block.instructions = updated
    return _rebuild_program(func_blocks)


def pass_global_constant_propagation(tac_program: TACProgram) -> TACProgram:
    """Global dataflow constant propagation across basic blocks in each CFG."""
    UNDEF = ("UNDEF",)
    NAC = ("NAC",)

    def meet_val(v1: tuple, v2: tuple) -> tuple:
        if v1 == UNDEF:
            return v2
        if v2 == UNDEF:
            return v1
        if v1 == NAC or v2 == NAC:
            return NAC
        if v1[1] == v2[1] and type(v1[1]) is type(v2[1]):
            return v1
        return NAC

    def transfer_instr(instr: TACInstruction, state: dict[str, tuple]) -> TACInstruction:
        const_map = {k: v[1] for k, v in state.items() if v[0] == "CONST"}
        sub = _substitute_uses(instr, const_map)
        def_var = _instr_def(sub)
        if def_var is not None:
            if sub.op == "ASSIGN" and _is_const(sub.arg1):
                state[def_var] = ("CONST", sub.arg1)
            elif sub.op == "ASSIGN" and _is_var(sub.arg1):
                state[def_var] = state.get(str(sub.arg1), UNDEF)
            elif sub.op in PURE_BINARY_OPS and _is_const(sub.arg1) and _is_const(sub.arg2):
                folded = _fold_binary(sub.op, sub.arg1, sub.arg2)
                state[def_var] = ("CONST", folded) if folded is not _NO_FOLD else NAC
            else:
                state[def_var] = NAC
        return sub

    func_blocks = _repartition(tac_program)
    for fb in func_blocks:
        if not fb.blocks:
            continue
        cfg = build_cfg(fb)
        param_vars = {str(h.arg1) for h in fb.header if h.op == "PARAM_DEF"}

        in_state: dict[str, dict[str, tuple]] = {bid: {} for bid in cfg.block_order}
        out_state: dict[str, dict[str, tuple]] = {bid: {} for bid in cfg.block_order}
        for p in param_vars:
            in_state[cfg.block_order[0]][p] = NAC

        changed = True
        while changed:
            changed = False
            for bid in cfg.block_order:
                preds = cfg.predecessors.get(bid, [])
                if preds:
                    merged: dict[str, tuple] = {}
                    all_vars: set[str] = set()
                    for p in preds:
                        all_vars.update(out_state[p].keys())
                    for var in all_vars:
                        acc = UNDEF
                        for p in preds:
                            acc = meet_val(acc, out_state[p].get(var, UNDEF))
                        merged[var] = acc
                    in_state[bid] = merged

                curr = dict(in_state[bid])
                for instr in cfg.blocks[bid].instructions:
                    transfer_instr(instr, curr)
                if curr != out_state[bid]:
                    out_state[bid] = curr
                    changed = True

        # Apply propagated constants
        for bid in cfg.block_order:
            curr = dict(in_state[bid])
            new_list: list[TACInstruction] = []
            for instr in cfg.blocks[bid].instructions:
                new_list.append(transfer_instr(instr, curr))
            cfg.blocks[bid].instructions = new_list

    return _rebuild_program(func_blocks)


def pass_copy_propagation(tac_program: TACProgram) -> TACProgram:
    """Propagate variable-to-variable copies (x = y) within each basic block."""
    func_blocks = _repartition(tac_program)
    for fb in func_blocks:
        for block in fb.blocks:
            copies: dict[str, object] = {}
            updated: list[TACInstruction] = []
            for instr in block.instructions:
                sub = _substitute_uses(instr, copies)
                def_var = _instr_def(sub)
                if def_var is not None:
                    # Invalidate any copy whose LHS or RHS is def_var
                    copies = {
                        k: v for k, v in copies.items() if k != def_var and v != def_var
                    }
                    if sub.op == "ASSIGN" and _is_var(sub.arg1) and sub.arg1 != def_var:
                        copies[def_var] = sub.arg1
                updated.append(sub)
            block.instructions = updated
    return _rebuild_program(func_blocks)


def pass_cse(tac_program: TACProgram) -> TACProgram:
    """Common Subexpression Elimination within basic blocks using Phase 4 BasicBlockDAG."""
    func_blocks = _repartition(tac_program)
    for fb in func_blocks:
        for block in fb.blocks:
            dag = BasicBlockDAG()
            node_holder: dict[int, str] = {}
            updated: list[TACInstruction] = []

            for instr in block.instructions:
                op = instr.op
                res = instr.result

                if op in PURE_BINARY_OPS and res is not None:
                    existed = _lookup_existing_binary(dag, op, instr.arg1, instr.arg2)
                    nid = dag.add_triple(res, op, instr.arg1, instr.arg2)
                    holder = node_holder.get(nid)
                    if existed and holder is not None and dag.var_to_node.get(holder) == nid and holder != res:
                        updated.append(TACInstruction("ASSIGN", arg1=holder, result=res))
                    else:
                        _invalidate_holder(node_holder, res)
                        node_holder[nid] = res
                        updated.append(copy.copy(instr))
                    continue

                if op in ("UNARY -", "UNARY +", "NOT", "WIDEN") and res is not None:
                    unary_key = op if op.startswith("UNARY") else op
                    existed = _lookup_existing_unary(dag, unary_key, instr.arg1)
                    nid = dag.add_triple(res, unary_key, instr.arg1, None)
                    holder = node_holder.get(nid)
                    if existed and holder is not None and dag.var_to_node.get(holder) == nid and holder != res:
                        updated.append(TACInstruction("ASSIGN", arg1=holder, result=res))
                    else:
                        _invalidate_holder(node_holder, res)
                        node_holder[nid] = res
                        updated.append(copy.copy(instr))
                    continue

                # Any other definition invalidates stale holder references to def_var
                def_var = _instr_def(instr)
                if def_var is not None:
                    _invalidate_holder(node_holder, def_var)
                    if op == "ASSIGN":
                        nid = dag.add_triple(def_var, "ASSIGN", instr.arg1, None)
                        if nid not in node_holder:
                            node_holder[nid] = def_var
                    else:
                        # Opaque definition (READ, CALL, ARRAY_LOAD): bind to a fresh leaf
                        fresh_nid = dag._new_node("LEAF", value=f"__opaque_{def_var}_{dag._next_id}")
                        dag.var_to_node[def_var] = fresh_nid
                updated.append(copy.copy(instr))

            block.instructions = updated
    return _rebuild_program(func_blocks)


def _invalidate_holder(node_holder: dict[int, str], var_name: str) -> None:
    stale = [nid for nid, holder in node_holder.items() if holder == var_name]
    for nid in stale:
        del node_holder[nid]


def _dag_operand_id(dag: BasicBlockDAG, val: object) -> int | None:
    if _is_var(val):
        return dag.var_to_node.get(str(val))
    return dag._leaf_table.get(("CONST", (type(val), val)))


def _lookup_existing_binary(dag: BasicBlockDAG, op: str, arg1: object, arg2: object) -> bool:
    l_id = _dag_operand_id(dag, arg1)
    r_id = _dag_operand_id(dag, arg2)
    if l_id is None or r_id is None:
        return False
    if op in ("+", "*", "==", "!=") and l_id > r_id:
        key = (op, r_id, l_id)
    else:
        key = (op, l_id, r_id)
    return key in dag._expr_table


def _lookup_existing_unary(dag: BasicBlockDAG, op: str, arg1: object) -> bool:
    c_id = _dag_operand_id(dag, arg1)
    if c_id is None:
        return False
    return (f"UNARY {op}", c_id, None) in dag._expr_table


def pass_loop_invariant_code_motion(tac_program: TACProgram) -> TACProgram:
    """Safely hoist loop-invariant pure instructions into a loop preheader."""
    func_blocks = _repartition(tac_program)
    for fb in func_blocks:
        if not fb.blocks:
            continue
        cfg = build_cfg(fb)
        if not cfg.back_edges:
            continue

        # Process each natural loop
        hoisted_for_header: dict[str, list[TACInstruction]] = {}
        removed_ids: set[int] = set()

        for tail, header in cfg.back_edges:
            loop_nodes = cfg.natural_loop(tail, header)
            outside_preds = [
                p for p in cfg.predecessors.get(header, []) if p not in loop_nodes
            ]
            # Require a single fall-through outside predecessor so preheader placement is 100% safe
            if len(outside_preds) != 1:
                continue
            pred_id = outside_preds[0]
            header_idx = cfg.block_order.index(header)
            if cfg.block_order.index(pred_id) != header_idx - 1:
                continue
            pred_instrs = cfg.blocks[pred_id].instructions
            if pred_instrs and pred_instrs[-1].op in ("GOTO", "IF_TRUE", "IF_FALSE", "RETURN"):
                continue

            # Collect all definitions inside the loop
            loop_def_counts: dict[str, int] = {}
            for bid in loop_nodes:
                for instr in cfg.blocks[bid].instructions:
                    d = _instr_def(instr)
                    if d is not None:
                        loop_def_counts[d] = loop_def_counts.get(d, 0) + 1
            loop_defs = set(loop_def_counts.keys())

            # Collect variables used outside the loop
            outside_uses: set[str] = set()
            for bid in cfg.block_order:
                if bid not in loop_nodes:
                    for instr in cfg.blocks[bid].instructions:
                        outside_uses.update(_instr_uses(instr))

            invariant_defs: set[str] = set()
            hoisted: list[TACInstruction] = []

            # Iterate until no more invariant instructions found
            changed = True
            while changed:
                changed = False
                for bid in cfg.block_order:
                    if bid not in loop_nodes:
                        continue
                    for instr in cfg.blocks[bid].instructions:
                        if id(instr) in removed_ids:
                            continue
                        if instr.op not in (PURE_BINARY_OPS | PURE_UNARY_OPS | {"ASSIGN"}):
                            continue
                        d = instr.result
                        if d is None or loop_def_counts.get(d, 0) != 1:
                            continue
                        # Ensure hoisting cannot clobber a variable needed outside if loop runs 0 times
                        if d in outside_uses and not TEMP_RE.match(d):
                            continue
                        uses = _instr_uses(instr)
                        if d in uses:
                            continue
                        if all((u not in loop_defs) or (u in invariant_defs) for u in uses):
                            invariant_defs.add(d)
                            hoisted.append(copy.copy(instr))
                            removed_ids.add(id(instr))
                            changed = True

            if hoisted:
                hoisted_for_header.setdefault(header, []).extend(hoisted)

        if hoisted_for_header:
            for block in fb.blocks:
                block.instructions = [
                    instr for instr in block.instructions if id(instr) not in removed_ids
                ]
                if block.block_id in hoisted_for_header:
                    # Insert hoisted instructions right BEFORE the header's LABEL
                    if block.instructions and block.instructions[0].op == "LABEL":
                        block.instructions = (
                            hoisted_for_header[block.block_id] + block.instructions
                        )
                    else:
                        block.instructions = (
                            hoisted_for_header[block.block_id] + block.instructions
                        )

    return _rebuild_program(func_blocks)


def pass_dead_code_elimination(tac_program: TACProgram) -> TACProgram:
    """Eliminate unreachable blocks and dead pure definitions via CFG liveness analysis."""
    func_blocks = _repartition(tac_program)
    for fb in func_blocks:
        if not fb.blocks:
            continue
        cfg = build_cfg(fb)

        # 1. Remove unreachable blocks from entry
        reachable: set[str] = set()
        if cfg.entry_block is not None:
            q = deque([cfg.entry_block])
            while q:
                b = q.popleft()
                if b in reachable:
                    continue
                reachable.add(b)
                for s in cfg.successors.get(b, []):
                    if s not in reachable:
                        q.append(s)
        fb.blocks = [b for b in fb.blocks if b.block_id in reachable]
        if not fb.blocks:
            continue

        # 2. Backward liveness analysis
        cfg = build_cfg(fb)
        live_in: dict[str, set[str]] = {b.block_id: set() for b in fb.blocks}
        live_out: dict[str, set[str]] = {b.block_id: set() for b in fb.blocks}

        changed = True
        while changed:
            changed = False
            for bid in reversed(cfg.block_order):
                new_out: set[str] = set()
                for s in cfg.successors.get(bid, []):
                    new_out.update(live_in[s])
                live_out[bid] = new_out

                live = set(new_out)
                for instr in reversed(cfg.blocks[bid].instructions):
                    d = _instr_def(instr)
                    if d is not None:
                        live.discard(d)
                    live.update(_instr_uses(instr))
                if live != live_in[bid]:
                    live_in[bid] = live
                    changed = True

        # 3. Sweep dead pure instructions (repeat within block until fixed point)
        for bid in cfg.block_order:
            block = cfg.blocks[bid]
            block_changed = True
            while block_changed:
                block_changed = False
                live = set(live_out[bid])
                kept_rev: list[TACInstruction] = []
                for instr in reversed(block.instructions):
                    d = _instr_def(instr)
                    if instr.op in PURE_DEF_OPS and d is not None and d not in live:
                        block_changed = True
                        continue
                    if d is not None:
                        live.discard(d)
                    live.update(_instr_uses(instr))
                    kept_rev.append(instr)
                block.instructions = list(reversed(kept_rev))

    return _rebuild_program(func_blocks)


def pass_peephole_vm_cleanup(tac_program: TACProgram) -> TACProgram:
    """Target-aware peephole pass for the register VM (redundant moves, temp fusion, fallthrough jumps)."""
    func_blocks = _repartition(tac_program)
    for fb in func_blocks:
        flat: list[TACInstruction] = []
        for b in fb.blocks:
            flat.extend(b.instructions)

        # Count variable uses across the function for safe temp fusion
        use_counts: dict[str, int] = {}
        for instr in flat:
            for u in _instr_uses(instr):
                use_counts[u] = use_counts.get(u, 0) + 1

        cleaned: list[TACInstruction] = []
        i = 0
        n = len(flat)
        while i < n:
            curr = flat[i]

            # 1. Remove self-move x = x
            if curr.op == "ASSIGN" and curr.result == curr.arg1:
                i += 1
                continue

            # 2. Remove GOTO L_k immediately followed by LABEL L_k:
            if curr.op == "GOTO" and i + 1 < n and flat[i + 1].op == "LABEL" and flat[i + 1].arg1 == curr.arg1:
                i += 1
                continue

            # 3. Fuse `t_k = <expr>; x = t_k` -> `x = <expr>` when t_k is single-use temp
            if (
                i + 1 < n
                and curr.op in (PURE_BINARY_OPS | PURE_UNARY_OPS | {"ARRAY_LOAD"})
                and curr.result is not None
                and TEMP_RE.match(curr.result)
                and use_counts.get(curr.result, 0) == 1
                and flat[i + 1].op == "ASSIGN"
                and flat[i + 1].arg1 == curr.result
                and flat[i + 1].result is not None
            ):
                fused = copy.copy(curr)
                fused.result = flat[i + 1].result
                cleaned.append(fused)
                i += 2
                continue

            cleaned.append(copy.copy(curr))
            i += 1

        fb.blocks = partition_function_blocks(
            fb.function_name, fb.header, cleaned, fb.footer
        ).blocks

    return _rebuild_program(func_blocks)


PASS_REGISTRY = {
    "constant_folding": pass_constant_folding,
    "local_constant_propagation": pass_local_constant_propagation,
    "global_constant_propagation": pass_global_constant_propagation,
    "copy_propagation": pass_copy_propagation,
    "cse": pass_cse,
    "loop_invariant_code_motion": pass_loop_invariant_code_motion,
    "dead_code_elimination": pass_dead_code_elimination,
    "peephole_vm_cleanup": pass_peephole_vm_cleanup,
}


@dataclass
class OptimizationReport:
    """Summary of an optimization run with before/after TAC and per-pass counts."""

    original_tac: TACProgram
    optimized_tac: TACProgram
    passes_run: list[str]
    original_count: int
    optimized_count: int
    pass_counts: list[tuple[str, int, int]] = field(default_factory=list)
    cfgs: dict[str, ControlFlowGraph] = field(default_factory=dict)

    def format_summary(self) -> str:
        lines = [
            f"Passes run: {', '.join(self.passes_run) if self.passes_run else 'None'}",
            f"Instructions: {self.original_count} -> {self.optimized_count}",
        ]
        for pname, before, after in self.pass_counts:
            lines.append(f"  - {pname}: {before} -> {after}")
        return "\n".join(lines)


class OptimizationManager:
    """Configurable manager that runs selected TAC optimization passes safely."""

    def __init__(self, enabled_passes: list[str] | None = None) -> None:
        if enabled_passes is None:
            self.enabled: dict[str, bool] = {p: True for p in ALL_PASSES}
        else:
            unknown = set(enabled_passes) - set(ALL_PASSES)
            if unknown:
                raise ValueError(f"Unknown optimization pass(es): {sorted(unknown)}")
            self.enabled = {p: (p in enabled_passes) for p in ALL_PASSES}

    def enable(self, pass_name: str) -> None:
        if pass_name not in PASS_REGISTRY:
            raise ValueError(f"Unknown optimization pass: {pass_name!r}")
        self.enabled[pass_name] = True

    def disable(self, pass_name: str) -> None:
        if pass_name not in PASS_REGISTRY:
            raise ValueError(f"Unknown optimization pass: {pass_name!r}")
        self.enabled[pass_name] = False

    def optimize(self, tac_program: TACProgram) -> OptimizationReport:
        """Return an OptimizationReport without mutating the input TACProgram."""
        original = TACProgram([copy.copy(i) for i in tac_program.instructions])
        current = TACProgram([copy.copy(i) for i in tac_program.instructions])
        passes_run: list[str] = []
        pass_counts: list[tuple[str, int, int]] = []

        for pass_name in ALL_PASSES:
            if not self.enabled.get(pass_name, False):
                continue
            before = len(current.instructions)
            current = PASS_REGISTRY[pass_name](current)
            after = len(current.instructions)
            passes_run.append(pass_name)
            pass_counts.append((pass_name, before, after))

        cfgs = build_program_cfgs(current)
        return OptimizationReport(
            original_tac=original,
            optimized_tac=current,
            passes_run=passes_run,
            original_count=len(original.instructions),
            optimized_count=len(current.instructions),
            pass_counts=pass_counts,
            cfgs=cfgs,
        )
