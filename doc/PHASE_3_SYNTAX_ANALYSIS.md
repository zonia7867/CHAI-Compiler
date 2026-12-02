# Phase 3: Syntax Analysis and Parsing Demonstrations

This document covers the main CHAI LL(1) recursive-descent parser and AST (`compiler/ast_nodes.py`, `compiler/parser.py`) as well as the separate educational parsing demonstrations in `parsing_demos/`.

---

## Part A: Main Compiler Parser and AST

### 1. AST Node Design (`compiler/ast_nodes.py`)

All AST nodes inherit from `ASTNode(line, column)` so later compiler phases (semantic analysis, TAC generation, and error diagnostics) retain exact source locations:

- **Program & Declarations:** `Program`, `MainRecipe`, `MethodDecl`, `Param`, `VarDecl`, `ArrayDecl`
- **Statements & Clauses:** `Block`, `AssignStmt`, `ServeStmt`, `TakeStmt`, `IfStmt`, `ChooseStmt`, `CaseClause`, `DefaultClause`, `RepeatStmt`, `WhileStmt`, `DoWhileStmt`, `ReturnStmt`, `BreakStmt`, `CallStmt`
- **Expressions:** `BinaryExpr`, `UnaryExpr`, `CallExpr`, `ArrayAccessExpr`, `IdentifierExpr`, `LiteralExpr`
- **Tree Visualization:** `format_ast(node)` renders any AST subtree as a readable indented Unicode tree (`├──` / `└──`).

> **Note on `CONTINUE`:** Prompt 03 mentions `CONTINUE` alongside `BREAK`, whereas the approved Phase 1 specification (`docs/LANGUAGE_SPECIFICATION.md`) and Phase 2 lexer (`compiler/tokens.py`) intentionally include only `BREAK` (no `CONTINUE` keyword). To preserve strict consistency with the approved grammar and lexer without unapproved syntax changes, no `ContinueStmt` was added.

### 2. Handwritten Recursive-Descent Parser (`compiler/parser.py`)

`Parser` consumes the `Token` list produced by `Lexer` and implements one parsing method per non-terminal of the approved Phase 1 LL(1) grammar:

- **Entry Point & Methods:** `_parse_method_decl` and `_parse_main_recipe` enforce top-level `METHOD`s around a single mandatory `RECIPE Main { ... }` block.
- **Expression Precedence & Associativity:**
  Stratified across 9 levels from lowest to highest:
  1. `OR` (left-associative)
  2. `AND` (left-associative)
  3. `NOT` (right-associative prefix)
  4. `==`, `!=` (left-associative)
  5. `<`, `<=`, `>`, `>=` (left-associative)
  6. `+`, `-` (left-associative)
  7. `*`, `/`, `%` (left-associative)
  8. unary `-`, `+` (right-associative prefix)
  9. Primary / postfix (`id`, `id(args)`, `id[idx]`, literals, `(expr)`)

  Left-associative binary operators iterate with `while self._match(...)` inside each level, directly implementing the `<..._tail>` grammar rules without deep right-leaning AST chains.
- **`IF` / `OTHERWISE` Binding:** Mandatory `{ ... }` blocks around `IF` and terminal `OTHERWISE` branches (`OTHERWISE IF` chains allowed) guarantee each `OTHERWISE` binds unambiguously to its enclosing `IF`.
- **Syntax Error Detection & Panic-Mode Recovery:**
  - `parse()` raises `ParseError(message, line, column, lexeme)` on the first syntax error.
  - `parse_with_recovery()` collects all recoverable syntax errors into `self.errors` by synchronizing at statement boundaries (`;`, `}`, `CASE`, `DEFAULT`, or statement-starting tokens) and top-level boundaries (`METHOD`, `RECIPE`).

---

## Part B: Educational Parsing Demonstrations (`parsing_demos/`)

All modules in `parsing_demos/` are **independent teaching demonstrations** using small, documented CHAI-inspired grammars (expressions, statements, assignments, braced blocks, and l-values). Every table and trace is computed algorithmically from its input grammar—nothing is hardcoded.

### 1. `FIRST` and `FOLLOW` (`parsing_demos/first_follow.py`)

- Defines `Production`, `Grammar`, `EPSILON = "ε"`, and `EOF_SYMBOL = "$"`.
- Computes `compute_nullable(grammar)`, `compute_first(grammar)`, `first_of_sequence(symbols, first_sets)`, and `compute_follow(grammar)` via fixed-point iteration.
- Includes `chai_expr_ll1_grammar()` for demonstration.

### 2. LL(1) Predictive Parser (`parsing_demos/ll1.py`)

- `build_ll1_table(grammar)` populates `table[(non_terminal, terminal)]` from `FIRST` and `FOLLOW` sets and reports any `FIRST/FIRST` or `FIRST/FOLLOW` `LL1Conflict`s.
- `parse_ll1(tokens, grammar)` runs an explicit predictive stack simulation returning `(accepted, trace, table_result)` with `(step, stack, remaining_input, action)`.
- Includes `chai_stmt_ll1_grammar()` (`SET`, `SERVE`, `IF`, and arithmetic expressions).

### 3. Operator-Precedence Parser (`parsing_demos/operator_precedence.py`)

- `build_operator_precedence_table()` constructs the `<.`, `=.`, `.>` matrix over `id, num, (, ), *, /, %, +, -, $` from operator precedence and left-associativity rules.
- `parse_operator_precedence(tokens)` shifts/reduces handles using the topmost stack terminal vs lookahead relation and returns a step-by-step trace.

### 4. Shift-Reduce Parser (`parsing_demos/shift_reduce.py`)

- `shift_reduce_parse(tokens, grammar)` demonstrates bottom-up stack shifting and handle reduction on `chai_shift_reduce_grammar()` (`SET id = E ;` with `+`, `-`, `*`, `/`, `(`, `)`, `id`, `num`), using `compute_follow(grammar)` to prevent premature reductions (such as reducing l-value `id` before `=` or reducing `E + T` before `*`).

### 5. LR Parser Family (`parsing_demos/lr_parsers.py`)

All four LR algorithms build real item sets via closure/GOTO and construct `ACTION`/`GOTO` tables from an augmented grammar (`S' -> S`):

| Algorithm | Builder | Table & Conflict Behavior |
| :--- | :--- | :--- |
| **LR(0)** | `build_lr0_table` | `LR0Item` closure/GOTO; places reductions across all terminals. Reports Shift/Reduce conflicts on `chai_lr_expr_grammar()`, conflict-free on `pure_lr0_grammar()`. |
| **SLR(1)** | `build_slr1_table` | Uses `LR(0)` automaton, restricting reductions of `A -> α` to `FOLLOW(A)`. Resolves `chai_lr_expr_grammar()`, but reports a Shift/Reduce conflict on `=` in `chai_lvalue_lr1_grammar()`. |
| **CLR(1)** | `build_clr1_table` | `LR1Item` closure/GOTO with exact 1-token lookaheads via `FIRST(βa)`. Resolves `chai_lvalue_lr1_grammar()` with zero conflicts. |
| **LALR(1)** | `build_lalr1_table` | Merges CLR(1) states sharing identical `LR(0)` cores (`(prod_index, dot)`), remaps GOTO transitions, and preserves conflict-free parsing on both `chai_lr_expr_grammar()` and `chai_lvalue_lr1_grammar()` with fewer states than CLR(1). |

- `parse_lr(tokens, table_result)` executes table-driven shift/reduce/goto/accept steps and produces `LRTraceStep` rows (`state_stack`, `symbol_stack`, `remaining_input`, `action`).
- **Scope Limitation:** LR tables are demonstrated on small documented CHAI-related grammars rather than the full 40+ non-terminal CHAI grammar, keeping state counts and tables readable for classroom inspection.
