# CHAI Compiler — Viva Preparation Guide

## Core Concepts & Direct Links to Implementation

1. **Why CHAI's grammar is LL(1) and how dangling `ELSE` (`OTHERWISE`) is resolved**
   - *Theory:* Unfactored grammars with left recursion or optional `IF` braces cause `FIRST/FIRST` and `FIRST/FOLLOW` conflicts.
   - *In CHAI:* `compiler/parser.py` implements the left-factored, left-recursion-eliminated grammar from `docs/PHASE_1_LANGUAGE_DESIGN.md`. Mandatory `{ ... }` braces around `IF` and terminal `OTHERWISE` blocks structurally eliminate dangling `OTHERWISE` ambiguity.

2. **Chomsky Hierarchy across compiler phases**
   - *Type 3 (Regular):* `compiler/lexer.py` (keywords, `[A-Za-z_][A-Za-z0-9_]*` identifiers, literals, non-nesting `/* ... */` comments).
   - *Type 2 (Context-Free):* `compiler/parser.py` (nested blocks, balanced parentheses, recursive expressions).
   - *Type 1 (Context-Sensitive):* `compiler/semantic_analyzer.py` (declare-before-use, type compatibility, `BREAK` nesting, `RETURN` coverage).

3. **Educational Parsers vs. Main Compiler Parser**
   - `compiler/parser.py` is a handwritten LL(1) recursive-descent parser.
   - `parsing_demos/` separately implements genuine algorithmic `FIRST`/`FOLLOW`, `LL(1)` conflict detection, operator-precedence matrices, shift-reduce tracing, and `LR(0)` / `SLR(1)` / `CLR(1)` / core-merged `LALR(1)` table builders on small documented grammars.

4. **S-Attributed vs. L-Attributed SDDs and Basic-Block DAGs**
   - `compiler/sdd_sdt.py`: S-attributed evaluates synthesized `val` and `ast` bottom-up; L-attributed propagates inherited `L.in_type` and `E'.inh` left-to-right, verified acyclic via Kahn's topological sort.
   - `compiler/dag.py`: `BasicBlockDAG` shares identical subexpressions (including commutative `+`, `*`, `==`, `!=`) and invalidates labels on reassignment.

5. **Three-Address Code & Short-Circuit Evaluation**
   - `compiler/tac.py` lowers `AND`/`OR` into conditional jumps (`IF_FALSE`/`IF_TRUE`) so `x != 0 AND (10 / x) > 1` never divides by zero when `x == 0`.
   - Shadowed block variables receive disambiguated TAC names (`x`, `x_2`) via `SemanticResult.resolved_symbols`.

6. **Basic Blocks, CFG, and Optimization Safety**
   - `compiler/basic_blocks.py` identifies leaders; `compiler/cfg.py` computes dominators and natural loops.
   - `compiler/optimizer.py` keeps 8 passes independently switchable: `global_constant_propagation` uses `{UNDEF, CONST, NAC}` lattice meet; `dead_code_elimination` uses backward liveness while preserving `READ`/`WRITE`/`CALL`/`ARRAY_STORE`; `loop_invariant_code_motion` only hoists from single-fallthrough-entry loops.

7. **Linear-Scan Register Allocation & Custom VM**
   - `compiler/target.py` computes loop-extended live intervals, allocates `R0`–`R5`, and spills excess live variables to frame memory slots using `R6`/`R7` scratch registers.
   - `compiler/virtual_machine.py` executes `TargetProgram` directly (no `eval()`/`exec()`), maintaining `CallFrame`s for recursion, bounds-checked arrays, and typed `TAKE`/`SERVE` I/O.
