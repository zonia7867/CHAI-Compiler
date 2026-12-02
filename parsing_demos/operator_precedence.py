"""Operator-precedence parsing demonstration for CHAI arithmetic expressions."""

from __future__ import annotations

from dataclasses import dataclass

EOF_SYMBOL = "$"

# Operators & terminals supported by the operator-precedence demonstration
PRECEDENCE_TERMINALS = ("id", "num", "(", ")", "*", "/", "%", "+", "-", "$")


@dataclass(frozen=True)
class OpPrecStep:
    """Single step in an operator-precedence parse trace."""

    step: int
    stack: str
    relation: str
    remaining_input: str
    action: str


def build_operator_precedence_table() -> dict[tuple[str, str], str | None]:
    """Construct the operator-precedence relation matrix (<., =., .>, or None).

    Precedence (lowest to highest):
      1. '$'
      2. '+', '-' (left-associative)
      3. '*', '/', '%' (left-associative)
      4. 'id', 'num'
    Parentheses '(' and ')' bind inside-out with '(' =. ')'.
    """
    table: dict[tuple[str, str], str | None] = {
        (a, b): None for a in PRECEDENCE_TERMINALS for b in PRECEDENCE_TERMINALS
    }

    prec = {"+": 1, "-": 1, "*": 2, "/": 2, "%": 2}
    ops = ("+", "-", "*", "/", "%")
    operands = ("id", "num")

    for a in PRECEDENCE_TERMINALS:
        for b in PRECEDENCE_TERMINALS:
            if a == "$" and b == "$":
                table[(a, b)] = None
            elif a == "$":
                if b in operands or b == "(" or b in ops:
                    table[(a, b)] = "<."
            elif b == "$":
                if a in operands or a == ")" or a in ops:
                    table[(a, b)] = ".>"
            elif a in operands:
                if b in ops or b == ")":
                    table[(a, b)] = ".>"
            elif b in operands:
                if a in ops or a == "(":
                    table[(a, b)] = "<."
            elif a == "(" and b == ")":
                table[(a, b)] = "=."
            elif a == "(":
                if b in ops or b == "(":
                    table[(a, b)] = "<."
            elif a == ")":
                if b in ops or b == ")":
                    table[(a, b)] = ".>"
            elif b == "(":
                if a in ops:
                    table[(a, b)] = "<."
            elif b == ")":
                if a in ops:
                    table[(a, b)] = ".>"
            elif a in ops and b in ops:
                table[(a, b)] = ".>" if prec[a] >= prec[b] else "<."

    return table


def _is_terminal(sym: str) -> bool:
    return sym in PRECEDENCE_TERMINALS


def _topmost_terminal(stack: list[str]) -> str:
    for sym in reversed(stack):
        if _is_terminal(sym):
            return sym
    return "$"


def parse_operator_precedence(
    tokens: list[str],
) -> tuple[bool, list[OpPrecStep], dict[tuple[str, str], str | None]]:
    """Parse an arithmetic token list using the generated operator-precedence table."""
    table = build_operator_precedence_table()
    input_buf = list(tokens) + [EOF_SYMBOL]
    stack: list[str] = [EOF_SYMBOL]
    cursor = 0
    step = 0
    trace: list[OpPrecStep] = []

    while True:
        step += 1
        top_term = _topmost_terminal(stack)
        lookahead = input_buf[cursor]
        stack_str = " ".join(stack)
        input_str = " ".join(input_buf[cursor:])

        if top_term == "$" and lookahead == "$":
            if stack == ["$", "E"]:
                trace.append(OpPrecStep(step, stack_str, "acc", input_str, "ACCEPT"))
                return True, trace, table
            trace.append(OpPrecStep(step, stack_str, "err", input_str, "Error: incomplete expression"))
            return False, trace, table

        if lookahead not in PRECEDENCE_TERMINALS:
            trace.append(
                OpPrecStep(step, stack_str, "err", input_str, f"Error: unknown token {lookahead!r}")
            )
            return False, trace, table

        rel = table.get((top_term, lookahead))
        if rel is None:
            trace.append(
                OpPrecStep(
                    step,
                    stack_str,
                    "err",
                    input_str,
                    f"Error: invalid adjacency {top_term} and {lookahead}",
                )
            )
            return False, trace, table

        if rel in ("<.", "=."):
            stack.append(lookahead)
            cursor += 1
            trace.append(OpPrecStep(step, stack_str, rel, input_str, f"Shift {lookahead}"))
        else:
            # Reduce handle at top of stack
            if stack[-1] in ("id", "num"):
                tok = stack.pop()
                stack.append("E")
                trace.append(OpPrecStep(step, stack_str, rel, input_str, f"Reduce E -> {tok}"))
            elif len(stack) >= 4 and stack[-3:] == ["(", "E", ")"]:
                stack = stack[:-3] + ["E"]
                trace.append(OpPrecStep(step, stack_str, rel, input_str, "Reduce E -> ( E )"))
            elif (
                len(stack) >= 4
                and stack[-3] == "E"
                and stack[-2] in ("+", "-", "*", "/", "%")
                and stack[-1] == "E"
            ):
                op = stack[-2]
                stack = stack[:-3] + ["E"]
                trace.append(OpPrecStep(step, stack_str, rel, input_str, f"Reduce E -> E {op} E"))
            else:
                trace.append(
                    OpPrecStep(step, stack_str, rel, input_str, "Error: no reducible handle")
                )
                return False, trace, table


def format_precedence_table(table: dict[tuple[str, str], str | None]) -> str:
    """Format the operator-precedence matrix as an aligned text grid."""
    header = "    " + " ".join(f"{t:>3}" for t in PRECEDENCE_TERMINALS)
    rows = [header, "-" * len(header)]
    for a in PRECEDENCE_TERMINALS:
        cells = " ".join(f"{(table[(a, b)] or '.'):>3}" for b in PRECEDENCE_TERMINALS)
        rows.append(f"{a:<3} {cells}")
    return "\n".join(rows)
