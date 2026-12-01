"""Hierarchical symbol table for CHAI supporting global, method, and block scopes."""

from __future__ import annotations

from dataclasses import dataclass

from compiler.errors import SemanticError


@dataclass
class Symbol:
    """Represents a declared variable, array, parameter, or method."""

    name: str
    data_type: str
    category: str  # "variable", "array", "parameter", "method"
    line: int
    column: int
    scope_name: str
    scope_level: int
    array_size: int | None = None
    param_types: tuple[str, ...] = ()
    param_names: tuple[str, ...] = ()
    mangled_name: str | None = None

    def signature_str(self) -> str:
        if self.category == "method":
            params = ", ".join(self.param_types)
            return f"{self.data_type} {self.name}({params})"
        if self.category == "array":
            return f"{self.data_type} {self.name}[{self.array_size}]"
        return f"{self.data_type} {self.name}"


class Scope:
    """Single lexical scope frame linked to its parent scope."""

    def __init__(self, name: str, level: int, parent: Scope | None = None) -> None:
        self.name = name
        self.level = level
        self.parent = parent
        self.symbols: dict[str, Symbol] = {}
        self.methods: dict[str, list[Symbol]] = {}


class SymbolTable:
    """Manages lexical scopes, symbol insertion/lookup, and method overloads."""

    def __init__(self) -> None:
        self.global_scope = Scope("global", 0, None)
        self.current_scope = self.global_scope
        self.all_scopes: list[Scope] = [self.global_scope]

    def enter_scope(self, name: str) -> Scope:
        new_scope = Scope(name, self.current_scope.level + 1, self.current_scope)
        self.current_scope = new_scope
        self.all_scopes.append(new_scope)
        return new_scope

    def exit_scope(self) -> Scope:
        if self.current_scope.parent is None:
            raise RuntimeError("Cannot exit the global scope.")
        exited = self.current_scope
        self.current_scope = self.current_scope.parent
        return exited

    def define_symbol(self, symbol: Symbol) -> Symbol:
        """Insert a variable, array, or parameter into the current scope."""
        if symbol.name in self.current_scope.symbols:
            existing = self.current_scope.symbols[symbol.name]
            raise SemanticError(
                f"Duplicate declaration of '{symbol.name}' in scope '{self.current_scope.name}' "
                f"(previously declared at line {existing.line}, column {existing.column})",
                symbol.line,
                symbol.column,
                symbol.name,
            )
        self.current_scope.symbols[symbol.name] = symbol
        return symbol

    def define_method(self, symbol: Symbol) -> Symbol:
        """Register a top-level METHOD (supporting parameter-type overloading)."""
        if symbol.name == "Main":
            raise SemanticError(
                "Method name 'Main' is reserved for the RECIPE Main entry point",
                symbol.line,
                symbol.column,
                symbol.name,
            )

        overloads = self.global_scope.methods.setdefault(symbol.name, [])
        for existing in overloads:
            if existing.param_types == symbol.param_types:
                raise SemanticError(
                    f"Duplicate method signature '{symbol.name}({', '.join(symbol.param_types)})' "
                    f"(previously declared at line {existing.line}, column {existing.column})",
                    symbol.line,
                    symbol.column,
                    symbol.name,
                )

        suffix = "_".join(symbol.param_types) if symbol.param_types else "NONE"
        symbol.mangled_name = f"{symbol.name}__{suffix}"
        overloads.append(symbol)
        return symbol

    def lookup_current_scope(self, name: str) -> Symbol | None:
        return self.current_scope.symbols.get(name)

    def lookup(self, name: str) -> Symbol | None:
        """Search from the innermost scope outward for a non-method symbol."""
        scope: Scope | None = self.current_scope
        while scope is not None:
            if name in scope.symbols:
                return scope.symbols[name]
            scope = scope.parent
        return None

    def lookup_methods(self, name: str) -> list[Symbol]:
        """Return all overloaded method symbols registered for 'name'."""
        return list(self.global_scope.methods.get(name, []))

    def all_symbols(self) -> list[Symbol]:
        """Collect all symbols across every scope created during analysis."""
        collected: list[Symbol] = []
        for overloads in self.global_scope.methods.values():
            collected.extend(overloads)
        for scope in self.all_scopes:
            collected.extend(scope.symbols.values())
        return collected

    def format_table(self) -> str:
        """Return a readable formatted table of all recorded symbols."""
        lines = [
            "Scope | Level | Category | Name | Type / Signature | Line:Col",
            "-" * 76,
        ]
        for sym in self.all_symbols():
            lines.append(
                f"{sym.scope_name:<16} | {sym.scope_level:<5} | {sym.category:<9} | "
                f"{sym.name:<12} | {sym.signature_str():<22} | {sym.line}:{sym.column}"
            )
        return "\n".join(lines)
