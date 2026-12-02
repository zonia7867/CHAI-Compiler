# Phase 4: Syntax-Directed Translation and Semantic Analysis

This document describes CHAI's hierarchical symbol table (`compiler/symbol_table.py`), static semantic analyzer (`compiler/semantic_analyzer.py`), educational SDD/SDT demonstrations (`compiler/sdd_sdt.py`), basic-block expression DAG (`compiler/dag.py`), and overloading/polymorphism design.

---

## 1. Hierarchical Symbol Table (`compiler/symbol_table.py`)

`SymbolTable` maintains a tree of lexical `Scope` frames (`global` level 0 → `method:<name>` / `main:Main` level 1 → `block@L...`, `if_then@L...`, `otherwise@L...`, `repeat@L...`, `while@L...`, `do_while@L...`, `case@L...`, `default@L...` level 2+):

- **Stored Symbol Metadata (`Symbol`):** `name`, `data_type`, `category` (`"variable"`, `"array"`, `"parameter"`, `"method"`), `line`, `column`, `scope_name`, `scope_level`, `array_size`, `param_types`, `param_names`, and `mangled_name`.
- **Scope Operations:**
  - `enter_scope(name)` and `exit_scope()` manage nested lexical scopes while preserving `all_scopes` for inspection and GUI display.
  - `define_symbol(sym)` checks duplicate declarations only within `current_scope`, permitting inner-block shadowing of outer blocks (while method bodies share level 1 with parameters so parameters cannot be redeclared directly inside the method body).
  - `lookup(name)` walks from `current_scope` outward through parent pointers.
  - `define_method(sym)` and `lookup_methods(name)` register and query top-level `METHOD` overloads in `global_scope`.

---

## 2. Semantic Analyzer and Type Checking (`compiler/semantic_analyzer.py`)

`SemanticAnalyzer.analyze(program)` runs in three clean passes (global method pre-registration for forward/mutual recursion, method bodies, and `RECIPE Main`) and produces a `SemanticResult` containing `symbol_table`, `expr_types`, `resolved_calls`, and `resolved_symbols`.

### Enforced Static Checks

| Check | Behavior |
| :--- | :--- |
| Declarations & Scoping | Undeclared identifiers/methods/arrays rejected; duplicate declarations in same scope rejected; inner-block shadowing allowed. |
| Type Compatibility | Static typing across `WHOLE`, `DECIMAL`, `LETTER`, `TEXT`, `BOOLEAN`, and return-only `VOID`. Implicit **`WHOLE` → `DECIMAL` widening only** (no implicit narrowing). |
| Operators | Arithmetic (`+ - * /` numeric, `TEXT + TEXT`, `%` `WHOLE`-only), relational (`< <= > >=` numeric), equality (`== !=` matching or numeric pair), logical (`AND OR NOT` `BOOLEAN`-only). |
| Conditions | `IF`, `WHILE`, `DO-WHILE`, and `REPEAT` conditions must evaluate to `BOOLEAN`. |
| `CHOOSE` / `CASE` | Selector must be `WHOLE`, `LETTER`, or `BOOLEAN`; `CASE` literal type must match selector; duplicate `CASE` values rejected; every `CASE` arm must end in `BREAK;` or `RETURN` (no implicit fall-through). |
| Arrays | Size must be `>= 1`; initializer list length must match size; index expression must be `WHOLE`; bare array names cannot be used as scalars. *(Runtime index bounds checks execute in Phase 6 VM.)* |
| Functions & `RETURN` | Parameter names unique; non-`VOID` methods must return on all control-flow paths; `VOID` methods/calls forbidden in expressions; `RECIPE Main` only allows bare `RETURN;`. |
| `BREAK` / `CONTINUE` | `BREAK;` allowed only inside loops or `CHOOSE`. *(`CONTINUE` is omitted because it is not part of the approved Phase 1 grammar / Phase 2 lexer.)* |

---

## 3. SDD and SDT Academic Demonstrations (`compiler/sdd_sdt.py`)

> **Honest Scope Note:** CHAI's main compiler parser (`compiler/parser.py`) is a handwritten LL(1) recursive-descent parser that constructs AST nodes directly, followed by `SemanticAnalyzer` for type/scope checks. It is **not** generated from a formal attribute grammar engine. `compiler/sdd_sdt.py` provides educational demonstrations connected to CHAI's rules:

1. **S-Attributed SDD (`evaluate_s_attributed_expr`):**
   - Uses synthesized attributes only (`val` and `ast` built from `compiler.ast_nodes`) over an arithmetic grammar (`E -> E + T | ...`), evaluated bottom-up via post-order traversal.
2. **L-Attributed SDD (`evaluate_l_attributed_decl`, `evaluate_l_attributed_expr`):**
   - `D -> T L, L -> id , L | id` passes `T.type` (synthesized) left-to-right as inherited attribute `L.in_type` (mirroring CHAI declaration typing).
   - `E -> T E', E' -> + T E' | - T E' | ε` evaluates left-associative expressions on an LL(1) grammar using inherited `E'.inh` and synthesized `E'.syn`.
3. **Dependency Graphs (`DependencyGraph`):**
   - Records attribute edges `(node.attr -> node.attr)` during evaluation and verifies acyclicity via Kahn's topological sort (`topological_order()`).
4. **SDT Actions (`demonstrate_sdt_actions`):**
   - Shows semantic rules (`{ ... }`) and sample 3-address emissions for CHAI `+` expressions, `SET` assignments, `IF`/`OTHERWISE`, and `WHILE` loops.

---

## 4. Basic-Block Expression DAG (`compiler/dag.py`)

`BasicBlockDAG` implements value numbering over AST statements (`from_stmts`) and 3-address triples (`add_triple`):

- Identical subexpressions such as `a = b + c; d = b + c; e = a + d;` share a single `+` node carrying labels `["a", "d"]`.
- Supports commutativity for `+`, `*`, `==`, `!=` (e.g., `b + c` and `c + b` share the same node).
- Reassigning a variable (`SET b = 10;`) updates `var_to_node["b"]` and detaches the old label so subsequent `b + c` builds a fresh DAG node rather than reusing stale values.
- Designed to be directly reusable for common-subexpression elimination in Phase 6 optimization.

---

## 5. Overloading and Polymorphism

- **Function Overloading (Implemented):** Consistent with Prompt 04 without altering the CHAI grammar, `SymbolTable.define_method` and `SemanticAnalyzer._resolve_call` support overloading `METHOD`s by parameter count and parameter-type signature (e.g., `combine(WHOLE, WHOLE)` vs `combine(DECIMAL, DECIMAL)`). Resolution prefers exact matches (0 widenings) over `WHOLE` → `DECIMAL` widening matches and rejects ambiguous ties (`SemanticError`). Each overload receives a unique `mangled_name` (e.g., `combine__WHOLE_WHOLE`) for Phase 5 TAC generation.
- **Operator Overloading vs. Function Overloading vs. Subtype Polymorphism:**
  - *Function overloading* (compile-time / ad-hoc): multiple functions share a name with distinct parameter signatures; resolved statically at call sites.
  - *Operator overloading* (ad-hoc): CHAI provides built-in operator typing for `+` (`WHOLE`/`DECIMAL` and `TEXT + TEXT`) and `==`/`!=`, but **user-defined operator overloading is not supported** (stated explicitly as a language limitation).
  - *Subtype polymorphism* (runtime dynamic dispatch): objects of a subtype behave as a supertype via inheritance/vtables; CHAI has no classes or inheritance, so subtype polymorphism does not apply (only numeric `WHOLE` → `DECIMAL` widening exists).
