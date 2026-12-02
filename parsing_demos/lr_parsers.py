"""Algorithmic LR(0), SLR(1), CLR(1), and LALR(1) parser table generators and driver."""

from __future__ import annotations

from dataclasses import dataclass

from parsing_demos.first_follow import (
    EOF_SYMBOL,
    EPSILON,
    Grammar,
    Production,
    compute_first,
    compute_follow,
    first_of_sequence,
)


@dataclass(frozen=True)
class LR0Item:
    prod_index: int
    dot: int

    def next_symbol(self, prods: list[Production]) -> str | None:
        rhs = prods[self.prod_index].rhs
        if prods[self.prod_index].is_epsilon() or self.dot >= len(rhs):
            return None
        return rhs[self.dot]

    def advance(self) -> LR0Item:
        return LR0Item(self.prod_index, self.dot + 1)

    def format(self, prods: list[Production]) -> str:
        p = prods[self.prod_index]
        if p.is_epsilon():
            return f"{p.lhs} -> ·"
        parts = list(p.rhs)
        parts.insert(self.dot, "·")
        return f"{p.lhs} -> {' '.join(parts)}"


@dataclass(frozen=True)
class LR1Item:
    prod_index: int
    dot: int
    lookahead: str

    @property
    def core(self) -> LR0Item:
        return LR0Item(self.prod_index, self.dot)

    def next_symbol(self, prods: list[Production]) -> str | None:
        rhs = prods[self.prod_index].rhs
        if prods[self.prod_index].is_epsilon() or self.dot >= len(rhs):
            return None
        return rhs[self.dot]

    def advance(self) -> LR1Item:
        return LR1Item(self.prod_index, self.dot + 1, self.lookahead)

    def format(self, prods: list[Production]) -> str:
        core_str = self.core.format(prods)
        return f"[{core_str}, {self.lookahead}]"


@dataclass(frozen=True)
class LRConflict:
    state: int
    symbol: str
    actions: tuple[str, ...]
    kind: str  # "Shift/Reduce" or "Reduce/Reduce"


@dataclass(frozen=True)
class LRTraceStep:
    step: int
    state_stack: str
    symbol_stack: str
    remaining_input: str
    action: str


@dataclass
class LRTableResult:
    algorithm: str  # "LR(0)", "SLR(1)", "CLR(1)", or "LALR(1)"
    augmented_grammar: Grammar
    states: list[frozenset[LR0Item] | frozenset[LR1Item]]
    transitions: dict[tuple[int, str], int]
    action: dict[tuple[int, str], list[str]]
    goto: dict[tuple[int, str], int]
    conflicts: list[LRConflict]

    @property
    def has_conflicts(self) -> bool:
        return len(self.conflicts) > 0


def _augment_grammar(grammar: Grammar) -> Grammar:
    aug_start = f"{grammar.start_symbol}'"
    while aug_start in grammar.non_terminals or aug_start in grammar.terminals:
        aug_start += "'"
    prods = [Production(aug_start, (grammar.start_symbol,))] + list(grammar.productions)
    return Grammar(aug_start, prods, grammar.non_terminals | {aug_start})


# ---------------------------------------------------------------------------
# LR(0) Automaton & Table Builders (LR(0) and SLR(1))
# ---------------------------------------------------------------------------


def closure_lr0(items: set[LR0Item] | frozenset[LR0Item], grammar: Grammar) -> frozenset[LR0Item]:
    prods = grammar.productions
    closure_set = set(items)
    added = True
    while added:
        added = False
        for item in list(closure_set):
            sym = item.next_symbol(prods)
            if sym is not None and grammar.is_non_terminal(sym):
                for idx, prod in enumerate(prods):
                    if prod.lhs == sym:
                        new_item = LR0Item(idx, 0)
                        if new_item not in closure_set:
                            closure_set.add(new_item)
                            added = True
    return frozenset(closure_set)


def goto_lr0(
    items: frozenset[LR0Item], symbol: str, grammar: Grammar
) -> frozenset[LR0Item]:
    prods = grammar.productions
    moved = {item.advance() for item in items if item.next_symbol(prods) == symbol}
    if not moved:
        return frozenset()
    return closure_lr0(moved, grammar)


def build_lr0_automaton(
    aug_grammar: Grammar,
) -> tuple[list[frozenset[LR0Item]], dict[tuple[int, str], int]]:
    initial = closure_lr0({LR0Item(0, 0)}, aug_grammar)
    states: list[frozenset[LR0Item]] = [initial]
    state_map: dict[frozenset[LR0Item], int] = {initial: 0}
    transitions: dict[tuple[int, str], int] = {}

    symbols = sorted(aug_grammar.non_terminals | aug_grammar.terminals)
    queue = [0]
    while queue:
        state_idx = queue.pop(0)
        state = states[state_idx]
        for sym in symbols:
            if sym == aug_grammar.start_symbol:
                continue
            target = goto_lr0(state, sym, aug_grammar)
            if not target:
                continue
            if target not in state_map:
                state_map[target] = len(states)
                states.append(target)
                queue.append(state_map[target])
            transitions[(state_idx, sym)] = state_map[target]

    return states, transitions


def _collect_conflicts(action: dict[tuple[int, str], list[str]]) -> list[LRConflict]:
    conflicts: list[LRConflict] = []
    for (state, sym), acts in sorted(action.items()):
        unique = list(dict.fromkeys(acts))
        action[(state, sym)] = unique
        if len(unique) > 1:
            has_shift = any(a.startswith("s") for a in unique)
            kind = "Shift/Reduce" if has_shift else "Reduce/Reduce"
            conflicts.append(LRConflict(state, sym, tuple(unique), kind))
    return conflicts


def build_lr0_table(grammar: Grammar) -> LRTableResult:
    """Algorithmically build an LR(0) parsing table."""
    aug = _augment_grammar(grammar)
    states, transitions = build_lr0_automaton(aug)
    action: dict[tuple[int, str], list[str]] = {}
    goto: dict[tuple[int, str], int] = {}
    all_terms = sorted(aug.terminals | {EOF_SYMBOL})

    for (src, sym), dst in transitions.items():
        if aug.is_non_terminal(sym):
            goto[(src, sym)] = dst
        else:
            action.setdefault((src, sym), []).append(f"s{dst}")

    for idx, state in enumerate(states):
        for item in state:
            if item.next_symbol(aug.productions) is None:
                if item.prod_index == 0:
                    action.setdefault((idx, EOF_SYMBOL), []).append("acc")
                else:
                    for term in all_terms:
                        action.setdefault((idx, term), []).append(f"r{item.prod_index}")

    conflicts = _collect_conflicts(action)
    return LRTableResult("LR(0)", aug, states, transitions, action, goto, conflicts)


def build_slr1_table(grammar: Grammar) -> LRTableResult:
    """Algorithmically build an SLR(1) parsing table using FOLLOW sets."""
    aug = _augment_grammar(grammar)
    states, transitions = build_lr0_automaton(aug)
    follow_sets = compute_follow(aug)
    action: dict[tuple[int, str], list[str]] = {}
    goto: dict[tuple[int, str], int] = {}

    for (src, sym), dst in transitions.items():
        if aug.is_non_terminal(sym):
            goto[(src, sym)] = dst
        else:
            action.setdefault((src, sym), []).append(f"s{dst}")

    for idx, state in enumerate(states):
        for item in state:
            if item.next_symbol(aug.productions) is None:
                if item.prod_index == 0:
                    action.setdefault((idx, EOF_SYMBOL), []).append("acc")
                else:
                    lhs = aug.productions[item.prod_index].lhs
                    for term in sorted(follow_sets[lhs]):
                        action.setdefault((idx, term), []).append(f"r{item.prod_index}")

    conflicts = _collect_conflicts(action)
    return LRTableResult("SLR(1)", aug, states, transitions, action, goto, conflicts)


# ---------------------------------------------------------------------------
# CLR(1) (Canonical LR(1)) and LALR(1) (Core-Merged) Builders
# ---------------------------------------------------------------------------


def closure_lr1(
    items: set[LR1Item] | frozenset[LR1Item],
    grammar: Grammar,
    first_sets: dict[str, set[str]],
) -> frozenset[LR1Item]:
    prods = grammar.productions
    closure_set = set(items)
    added = True
    while added:
        added = False
        for item in list(closure_set):
            sym = item.next_symbol(prods)
            if sym is not None and grammar.is_non_terminal(sym):
                rhs = prods[item.prod_index].rhs
                beta = () if prods[item.prod_index].is_epsilon() else rhs[item.dot + 1 :]
                lookaheads = first_of_sequence(beta + (item.lookahead,), first_sets) - {EPSILON}
                for idx, prod in enumerate(prods):
                    if prod.lhs == sym:
                        for la in lookaheads:
                            new_item = LR1Item(idx, 0, la)
                            if new_item not in closure_set:
                                closure_set.add(new_item)
                                added = True
    return frozenset(closure_set)


def goto_lr1(
    items: frozenset[LR1Item],
    symbol: str,
    grammar: Grammar,
    first_sets: dict[str, set[str]],
) -> frozenset[LR1Item]:
    prods = grammar.productions
    moved = {item.advance() for item in items if item.next_symbol(prods) == symbol}
    if not moved:
        return frozenset()
    return closure_lr1(moved, grammar, first_sets)


def build_clr1_automaton(
    aug_grammar: Grammar,
) -> tuple[list[frozenset[LR1Item]], dict[tuple[int, str], int]]:
    first_sets = compute_first(aug_grammar)
    initial = closure_lr1({LR1Item(0, 0, EOF_SYMBOL)}, aug_grammar, first_sets)
    states: list[frozenset[LR1Item]] = [initial]
    state_map: dict[frozenset[LR1Item], int] = {initial: 0}
    transitions: dict[tuple[int, str], int] = {}

    symbols = sorted(aug_grammar.non_terminals | aug_grammar.terminals)
    queue = [0]
    while queue:
        state_idx = queue.pop(0)
        state = states[state_idx]
        for sym in symbols:
            if sym == aug_grammar.start_symbol:
                continue
            target = goto_lr1(state, sym, aug_grammar, first_sets)
            if not target:
                continue
            if target not in state_map:
                state_map[target] = len(states)
                states.append(target)
                queue.append(state_map[target])
            transitions[(state_idx, sym)] = state_map[target]

    return states, transitions


def _build_lr1_table_from_automaton(
    algorithm: str,
    aug: Grammar,
    states: list[frozenset[LR1Item]],
    transitions: dict[tuple[int, str], int],
) -> LRTableResult:
    action: dict[tuple[int, str], list[str]] = {}
    goto: dict[tuple[int, str], int] = {}

    for (src, sym), dst in transitions.items():
        if aug.is_non_terminal(sym):
            goto[(src, sym)] = dst
        else:
            action.setdefault((src, sym), []).append(f"s{dst}")

    for idx, state in enumerate(states):
        for item in state:
            if item.next_symbol(aug.productions) is None:
                if item.prod_index == 0 and item.lookahead == EOF_SYMBOL:
                    action.setdefault((idx, EOF_SYMBOL), []).append("acc")
                elif item.prod_index != 0:
                    action.setdefault((idx, item.lookahead), []).append(f"r{item.prod_index}")

    conflicts = _collect_conflicts(action)
    return LRTableResult(algorithm, aug, states, transitions, action, goto, conflicts)


def build_clr1_table(grammar: Grammar) -> LRTableResult:
    """Algorithmically build a Canonical LR(1) parsing table."""
    aug = _augment_grammar(grammar)
    states, transitions = build_clr1_automaton(aug)
    return _build_lr1_table_from_automaton("CLR(1)", aug, states, transitions)


def build_lalr1_table(grammar: Grammar) -> LRTableResult:
    """Build an LALR(1) table by merging CLR(1) states with identical LR(0) cores."""
    aug = _augment_grammar(grammar)
    clr_states, clr_transitions = build_clr1_automaton(aug)

    core_to_merged_idx: dict[frozenset[LR0Item], int] = {}
    clr_to_merged: dict[int, int] = {}
    merged_items: list[set[LR1Item]] = []

    for clr_idx, state in enumerate(clr_states):
        core = frozenset(item.core for item in state)
        if core not in core_to_merged_idx:
            core_to_merged_idx[core] = len(merged_items)
            merged_items.append(set())
        m_idx = core_to_merged_idx[core]
        clr_to_merged[clr_idx] = m_idx
        merged_items[m_idx].update(state)

    lalr_states = [frozenset(items) for items in merged_items]
    lalr_transitions: dict[tuple[int, str], int] = {}
    for (src, sym), dst in clr_transitions.items():
        lalr_transitions[(clr_to_merged[src], sym)] = clr_to_merged[dst]

    return _build_lr1_table_from_automaton("LALR(1)", aug, lalr_states, lalr_transitions)


# ---------------------------------------------------------------------------
# LR Table-Driven Parser Trace
# ---------------------------------------------------------------------------


def parse_lr(
    tokens: list[str], table_result: LRTableResult
) -> tuple[bool, list[LRTraceStep]]:
    """Execute a table-driven LR parse using generated ACTION and GOTO tables."""
    if table_result.has_conflicts:
        return (
            False,
            [
                LRTraceStep(
                    0,
                    "0",
                    "$",
                    " ".join(tokens + [EOF_SYMBOL]),
                    f"Cannot parse deterministically: {len(table_result.conflicts)} conflict(s)",
                )
            ],
        )

    prods = table_result.augmented_grammar.productions
    input_buf = list(tokens) + [EOF_SYMBOL]
    state_stack: list[int] = [0]
    symbol_stack: list[str] = [EOF_SYMBOL]
    cursor = 0
    step = 0
    trace: list[LRTraceStep] = []

    while True:
        step += 1
        state = state_stack[-1]
        lookahead = input_buf[cursor]
        s_str = " ".join(str(s) for s in state_stack)
        sym_str = " ".join(symbol_stack)
        in_str = " ".join(input_buf[cursor:])

        acts = table_result.action.get((state, lookahead))
        if not acts:
            trace.append(
                LRTraceStep(
                    step, s_str, sym_str, in_str, f"Syntax Error at state {state} on {lookahead!r}"
                )
            )
            return False, trace

        act = acts[0]
        if act == "acc":
            trace.append(LRTraceStep(step, s_str, sym_str, in_str, "ACCEPT"))
            return True, trace

        if act.startswith("s"):
            next_state = int(act[1:])
            state_stack.append(next_state)
            symbol_stack.append(lookahead)
            cursor += 1
            trace.append(LRTraceStep(step, s_str, sym_str, in_str, f"Shift {lookahead} -> s{next_state}"))
        elif act.startswith("r"):
            prod_idx = int(act[1:])
            prod = prods[prod_idx]
            pop_count = 0 if prod.is_epsilon() else len(prod.rhs)
            for _ in range(pop_count):
                state_stack.pop()
                symbol_stack.pop()
            top_state = state_stack[-1]
            goto_state = table_result.goto.get((top_state, prod.lhs))
            if goto_state is None:
                trace.append(
                    LRTraceStep(step, s_str, sym_str, in_str, f"GOTO Error ({top_state}, {prod.lhs})")
                )
                return False, trace
            state_stack.append(goto_state)
            symbol_stack.append(prod.lhs)
            trace.append(
                LRTraceStep(step, s_str, sym_str, in_str, f"Reduce {prod} (goto {goto_state})")
            )


# ---------------------------------------------------------------------------
# Documented Educational Sample Grammars
# ---------------------------------------------------------------------------


def chai_lr_expr_grammar() -> Grammar:
    """Small CHAI-inspired expression grammar (SLR(1), CLR(1), LALR(1); LR(0) has conflicts)."""
    return Grammar.from_rules(
        "E",
        [
            ("E", ["E", "+", "T"]),
            ("E", ["T"]),
            ("T", ["T", "*", "F"]),
            ("T", ["F"]),
            ("F", ["(", "E", ")"]),
            ("F", ["id"]),
        ],
    )


def chai_lvalue_lr1_grammar() -> Grammar:
    """Classic assignment/lvalue grammar separating SLR(1) (conflict) from CLR(1)/LALR(1)."""
    return Grammar.from_rules(
        "S",
        [
            ("S", ["L", "=", "R"]),
            ("S", ["R"]),
            ("L", ["arr", "R"]),
            ("L", ["id"]),
            ("R", ["L"]),
        ],
    )


def pure_lr0_grammar() -> Grammar:
    """Conflict-free LR(0) grammar modeling braced CHAI blocks."""
    return Grammar.from_rules(
        "B",
        [
            ("B", ["{", "B", "}"]),
            ("B", ["id"]),
        ],
    )
