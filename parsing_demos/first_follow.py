"""Grammar representation and genuine iterative FIRST / FOLLOW computation."""

from __future__ import annotations

from dataclasses import dataclass

EPSILON = "ε"
EOF_SYMBOL = "$"


@dataclass(frozen=True)
class Production:
    """Represents a single context-free grammar production LHS -> RHS."""

    lhs: str
    rhs: tuple[str, ...]

    def is_epsilon(self) -> bool:
        return self.rhs == (EPSILON,) or len(self.rhs) == 0

    def __str__(self) -> str:
        rhs_str = EPSILON if self.is_epsilon() else " ".join(self.rhs)
        return f"{self.lhs} -> {rhs_str}"


class Grammar:
    """Context-free grammar with explicit non-terminals, terminals, and start symbol."""

    def __init__(
        self,
        start_symbol: str,
        productions: list[Production],
        non_terminals: set[str] | None = None,
    ) -> None:
        self.start_symbol = start_symbol
        self.productions = list(productions)
        if non_terminals is not None:
            self.non_terminals = set(non_terminals)
        else:
            self.non_terminals = {p.lhs for p in self.productions}

        self.terminals: set[str] = set()
        for prod in self.productions:
            for sym in prod.rhs:
                if sym != EPSILON and sym not in self.non_terminals:
                    self.terminals.add(sym)

    def productions_for(self, non_terminal: str) -> list[Production]:
        return [p for p in self.productions if p.lhs == non_terminal]

    def is_non_terminal(self, symbol: str) -> bool:
        return symbol in self.non_terminals

    def is_terminal(self, symbol: str) -> bool:
        return symbol != EPSILON and symbol not in self.non_terminals

    @classmethod
    def from_rules(
        cls, start_symbol: str, rules: list[tuple[str, list[str]]]
    ) -> Grammar:
        prods = [
            Production(lhs, (EPSILON,) if not rhs or rhs == [EPSILON] else tuple(rhs))
            for lhs, rhs in rules
        ]
        return cls(start_symbol, prods)


def compute_nullable(grammar: Grammar) -> set[str]:
    """Return the set of non-terminals that can derive epsilon."""
    nullable: set[str] = set()
    changed = True
    while changed:
        changed = False
        for prod in grammar.productions:
            if prod.lhs in nullable:
                continue
            if prod.is_epsilon() or all(sym in nullable for sym in prod.rhs):
                nullable.add(prod.lhs)
                changed = True
    return nullable


def compute_first(grammar: Grammar) -> dict[str, set[str]]:
    """Compute FIRST(X) for every terminal and non-terminal in the grammar."""
    first: dict[str, set[str]] = {nt: set() for nt in grammar.non_terminals}
    for term in grammar.terminals:
        first[term] = {term}
    first[EOF_SYMBOL] = {EOF_SYMBOL}

    changed = True
    while changed:
        changed = False
        for prod in grammar.productions:
            target = first[prod.lhs]
            if prod.is_epsilon():
                if EPSILON not in target:
                    target.add(EPSILON)
                    changed = True
                continue

            all_nullable = True
            for sym in prod.rhs:
                sym_first = first.setdefault(sym, {sym})
                before = len(target)
                target.update(sym_first - {EPSILON})
                if len(target) > before:
                    changed = True
                if EPSILON not in sym_first:
                    all_nullable = False
                    break

            if all_nullable and EPSILON not in target:
                target.add(EPSILON)
                changed = True

    return first


def first_of_sequence(
    symbols: tuple[str, ...] | list[str], first_sets: dict[str, set[str]]
) -> set[str]:
    """Compute FIRST(alpha) for a sequence of grammar symbols."""
    if not symbols or tuple(symbols) == (EPSILON,):
        return {EPSILON}

    result: set[str] = set()
    for sym in symbols:
        if sym == EPSILON:
            continue
        sym_first = first_sets.get(sym, {sym})
        result.update(sym_first - {EPSILON})
        if EPSILON not in sym_first:
            return result
    result.add(EPSILON)
    return result


def compute_follow(
    grammar: Grammar, first_sets: dict[str, set[str]] | None = None
) -> dict[str, set[str]]:
    """Compute FOLLOW(A) for every non-terminal A in the grammar."""
    if first_sets is None:
        first_sets = compute_first(grammar)

    follow: dict[str, set[str]] = {nt: set() for nt in grammar.non_terminals}
    follow[grammar.start_symbol].add(EOF_SYMBOL)

    changed = True
    while changed:
        changed = False
        for prod in grammar.productions:
            if prod.is_epsilon():
                continue
            rhs = prod.rhs
            for i, sym in enumerate(rhs):
                if not grammar.is_non_terminal(sym):
                    continue
                trailer = rhs[i + 1 :]
                trailer_first = first_of_sequence(trailer, first_sets)
                before = len(follow[sym])
                follow[sym].update(trailer_first - {EPSILON})
                if EPSILON in trailer_first:
                    follow[sym].update(follow[prod.lhs])
                if len(follow[sym]) > before:
                    changed = True

    return follow


def chai_expr_ll1_grammar() -> Grammar:
    """Return an LL(1) CHAI-style arithmetic & comparison expression grammar."""
    return Grammar.from_rules(
        "E",
        [
            ("E", ["T", "E'"]),
            ("E'", ["+", "T", "E'"]),
            ("E'", ["-", "T", "E'"]),
            ("E'", [EPSILON]),
            ("T", ["F", "T'"]),
            ("T'", ["*", "F", "T'"]),
            ("T'", ["/", "F", "T'"]),
            ("T'", ["%", "F", "T'"]),
            ("T'", [EPSILON]),
            ("F", ["(", "E", ")"]),
            ("F", ["id"]),
            ("F", ["num"]),
        ],
    )


def format_first_follow_table(grammar: Grammar) -> str:
    """Format FIRST and FOLLOW sets for readable CLI/GUI display."""
    first_sets = compute_first(grammar)
    follow_sets = compute_follow(grammar, first_sets)
    lines = ["Non-Terminal | FIRST | FOLLOW", "-" * 50]
    for nt in sorted(grammar.non_terminals):
        f_str = ", ".join(sorted(first_sets[nt]))
        fl_str = ", ".join(sorted(follow_sets[nt]))
        lines.append(f"{nt:<12} | {{{f_str}}} | {{{fl_str}}}")
    return "\n".join(lines)
