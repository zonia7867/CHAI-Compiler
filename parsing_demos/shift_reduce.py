"""Shift-reduce parsing demonstration showing stack, input, and shift/reduce actions."""

from __future__ import annotations

from dataclasses import dataclass

from parsing_demos.first_follow import EOF_SYMBOL, Grammar, Production, compute_follow


@dataclass(frozen=True)
class ShiftReduceStep:
    """Single step in a shift-reduce parse trace."""

    step: int
    stack: str
    remaining_input: str
    action: str


def chai_shift_reduce_grammar() -> Grammar:
    """CHAI-inspired assignment and arithmetic grammar for shift-reduce demo."""
    return Grammar.from_rules(
        "S",
        [
            ("S", ["SET", "id", "=", "E", ";"]),
            ("E", ["E", "+", "T"]),
            ("E", ["E", "-", "T"]),
            ("E", ["T"]),
            ("T", ["T", "*", "F"]),
            ("T", ["T", "/", "F"]),
            ("T", ["F"]),
            ("F", ["(", "E", ")"]),
            ("F", ["id"]),
            ("F", ["num"]),
        ],
    )


def shift_reduce_parse(
    tokens: list[str], grammar: Grammar
) -> tuple[bool, list[ShiftReduceStep]]:
    """Simulate a bottom-up shift-reduce parse guided by grammar handles and FOLLOW sets."""
    follow_sets = compute_follow(grammar)
    input_buf = list(tokens) + [EOF_SYMBOL]
    stack: list[str] = [EOF_SYMBOL]
    cursor = 0
    step = 0
    trace: list[ShiftReduceStep] = []

    while True:
        step += 1
        stack_str = " ".join(stack)
        input_str = " ".join(input_buf[cursor:])
        lookahead = input_buf[cursor]

        if stack == [EOF_SYMBOL, grammar.start_symbol] and lookahead == EOF_SYMBOL:
            trace.append(ShiftReduceStep(step, stack_str, input_str, "ACCEPT"))
            return True, trace

        # Look for a matching RHS handle whose LHS FOLLOW set permits reduction
        matched: Production | None = None
        for prod in sorted(grammar.productions, key=lambda p: len(p.rhs), reverse=True):
            if prod.is_epsilon():
                continue
            k = len(prod.rhs)
            if (
                len(stack) - 1 >= k
                and tuple(stack[-k:]) == prod.rhs
                and lookahead in follow_sets[prod.lhs]
            ):
                matched = prod
                break

        if matched is not None:
            k = len(matched.rhs)
            stack = stack[:-k] + [matched.lhs]
            trace.append(
                ShiftReduceStep(step, stack_str, input_str, f"Reduce by {matched}")
            )
            continue

        if lookahead != EOF_SYMBOL:
            stack.append(lookahead)
            cursor += 1
            trace.append(ShiftReduceStep(step, stack_str, input_str, f"Shift {lookahead}"))
            continue

        trace.append(ShiftReduceStep(step, stack_str, input_str, "REJECT (syntax error)"))
        return False, trace
