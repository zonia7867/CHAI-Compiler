"""LL(1) predictive parsing table builder, conflict detector, and trace simulator."""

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
class LL1Conflict:
    """Describes an LL(1) table collision on (non_terminal, terminal)."""

    non_terminal: str
    terminal: str
    productions: tuple[Production, ...]
    kind: str  # "FIRST/FIRST" or "FIRST/FOLLOW"


@dataclass(frozen=True)
class LL1TraceStep:
    """Single step in an LL(1) predictive parse trace."""

    step: int
    stack: str
    remaining_input: str
    action: str


@dataclass
class LL1TableResult:
    """Generated LL(1) parsing table, FIRST/FOLLOW sets, and detected conflicts."""

    grammar: Grammar
    first_sets: dict[str, set[str]]
    follow_sets: dict[str, set[str]]
    table: dict[tuple[str, str], list[Production]]
    conflicts: list[LL1Conflict]

    @property
    def is_ll1(self) -> bool:
        return len(self.conflicts) == 0


def build_ll1_table(grammar: Grammar) -> LL1TableResult:
    """Algorithmically construct an LL(1) parsing table and detect any conflicts."""
    first_sets = compute_first(grammar)
    follow_sets = compute_follow(grammar, first_sets)
    table: dict[tuple[str, str], list[Production]] = {}

    for prod in grammar.productions:
        rhs_first = first_of_sequence(prod.rhs, first_sets)
        for terminal in rhs_first - {EPSILON}:
            table.setdefault((prod.lhs, terminal), []).append(prod)
        if EPSILON in rhs_first:
            for follow_sym in follow_sets[prod.lhs]:
                table.setdefault((prod.lhs, follow_sym), []).append(prod)

    conflicts: list[LL1Conflict] = []
    for (nt, term), prods in sorted(table.items()):
        if len(prods) > 1:
            has_eps = any(EPSILON in first_of_sequence(p.rhs, first_sets) for p in prods)
            kind = "FIRST/FOLLOW" if has_eps else "FIRST/FIRST"
            conflicts.append(LL1Conflict(nt, term, tuple(prods), kind))

    return LL1TableResult(grammar, first_sets, follow_sets, table, conflicts)


def parse_ll1(
    tokens: list[str], grammar: Grammar
) -> tuple[bool, list[LL1TraceStep], LL1TableResult]:
    """Trace predictive LL(1) parsing for a token list using the generated table."""
    table_result = build_ll1_table(grammar)
    if not table_result.is_ll1:
        return (
            False,
            [
                LL1TraceStep(
                    0,
                    f"$ {grammar.start_symbol}",
                    " ".join(tokens + [EOF_SYMBOL]),
                    f"Cannot parse: grammar has {len(table_result.conflicts)} LL(1) conflict(s)",
                )
            ],
            table_result,
        )

    input_buf = list(tokens) + [EOF_SYMBOL]
    stack: list[str] = [EOF_SYMBOL, grammar.start_symbol]
    cursor = 0
    step = 0
    trace: list[LL1TraceStep] = []

    while stack:
        step += 1
        top = stack[-1]
        lookahead = input_buf[cursor]
        stack_str = " ".join(stack)
        input_str = " ".join(input_buf[cursor:])

        if top == EOF_SYMBOL and lookahead == EOF_SYMBOL:
            trace.append(LL1TraceStep(step, stack_str, input_str, "ACCEPT"))
            return True, trace, table_result

        if not grammar.is_non_terminal(top):
            if top == lookahead:
                stack.pop()
                cursor += 1
                trace.append(LL1TraceStep(step, stack_str, input_str, f"Match {lookahead}"))
            else:
                trace.append(
                    LL1TraceStep(
                        step,
                        stack_str,
                        input_str,
                        f"Syntax Error: expected {top}, found {lookahead}",
                    )
                )
                return False, trace, table_result
        else:
            prods = table_result.table.get((top, lookahead))
            if not prods:
                trace.append(
                    LL1TraceStep(
                        step,
                        stack_str,
                        input_str,
                        f"Syntax Error: no table entry for ({top}, {lookahead})",
                    )
                )
                return False, trace, table_result

            chosen = prods[0]
            stack.pop()
            if not chosen.is_epsilon():
                for sym in reversed(chosen.rhs):
                    stack.append(sym)
            trace.append(LL1TraceStep(step, stack_str, input_str, f"Output {chosen}"))

    return False, trace, table_result


def chai_stmt_ll1_grammar() -> Grammar:
    """Small LL(1) CHAI-inspired statement + expression grammar."""
    return Grammar.from_rules(
        "S",
        [
            ("S", ["SET", "id", "=", "E", ";"]),
            ("S", ["SERVE", "(", "E", ")", ";"]),
            ("S", ["IF", "(", "E", ")", "{", "S", "}"]),
            ("E", ["T", "E'"]),
            ("E'", ["+", "T", "E'"]),
            ("E'", ["-", "T", "E'"]),
            ("E'", [EPSILON]),
            ("T", ["F", "T'"]),
            ("T'", ["*", "F", "T'"]),
            ("T'", ["/", "F", "T'"]),
            ("T'", [EPSILON]),
            ("F", ["(", "E", ")"]),
            ("F", ["id"]),
            ("F", ["num"]),
        ],
    )
