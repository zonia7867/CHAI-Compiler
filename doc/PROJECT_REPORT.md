# CHAI Compiler Construction — Academic Project Report

**Course:** Compiler Construction  
**Project Title:** CHAI (*Cooking and Algorithmic Instruction Language*)  
**Team Members:** `[Student Name 1 — Roll/ID]`, `[Student Name 2 — Roll/ID]`, `[Student Name 3 — Roll/ID]`  
**Instructor:** `[Instructor Name]`  
**Submission Date:** `[Submission Date]`

---

## 1. Abstract

CHAI (*"Where Every Program Becomes a Recipe"*) is a statically typed, imperative teaching programming language and 7-phase compiler implemented in Python 3.11+. Rather than translating CHAI into Python or relying on `eval()`/`exec()`, the compiler executes a complete pipeline: handwritten lexical scanner, LL(1) recursive-descent parser, hierarchical symbol table and static semantic analyzer, Three-Address Code (TAC) generator, CFG-based optimizer with 8 switchable passes, linear-scan register allocator, and a custom register-based Virtual Machine, accessible through both a CLI (`main.py`) and a Streamlit mini-IDE (`app.py`).

---

## 2. Language Design & Formal Grammar (Phase 1)

- **Structure:** Zero or more top-level `METHOD` declarations and one mandatory `RECIPE Main { ... }` entry point (`docs/LANGUAGE_SPECIFICATION.md`).
- **Types & Conversions:** `WHOLE`, `DECIMAL`, `LETTER`, `TEXT`, `BOOLEAN`, and return-only `VOID`, with implicit `WHOLE` → `DECIMAL` widening only.
- **Ambiguity & Chomsky Classification:** Mandatory `{ ... }` braces on `IF` and terminal `OTHERWISE` blocks eliminate dangling `ELSE` ambiguity; left-recursion elimination and left factoring yield a deterministic LL(1) context-free grammar (Type 2), while regular tokens (Type 3) and static semantic checks (Type 1 constraints) are cleanly separated (`docs/PHASE_1_LANGUAGE_DESIGN.md`).

---

## 3. Compiler Implementation (Phases 2–7)

1. **Lexical Analysis (`compiler/lexer.py`, `compiler/tokens.py`):** Index-based scanner with 1–2 char lookahead, 27 case-sensitive uppercase keywords, longest-match operators, escape sequences, `//` and non-nesting `/* ... */` comments, and line/column `LexicalError` reporting.
2. **Syntax Analysis & Parsing Demos (`compiler/parser.py`, `compiler/ast_nodes.py`, `parsing_demos/`):** Handwritten LL(1) recursive-descent parser with 9-level operator precedence, Unicode AST tree visualization, and panic-mode recovery; accompanied by standalone algorithmic `FIRST`/`FOLLOW`, `LL(1)` conflict detection, operator-precedence, shift-reduce, and `LR(0)`/`SLR(1)`/`CLR(1)`/`LALR(1)` demonstrations.
3. **Semantic Analysis, SDD/SDT & DAG (`compiler/symbol_table.py`, `compiler/semantic_analyzer.py`, `compiler/sdd_sdt.py`, `compiler/dag.py`):** Hierarchical scopes, type/array/control-flow/`RETURN`/`BREAK` checks, no-fall-through `CHOOSE`/`CASE` validation, parameter-type `METHOD` overloading, S/L-attributed SDDs with Kahn topological dependency verification, and value-numbered `BasicBlockDAG`.
4. **Intermediate Code Generation (`compiler/tac.py`):** TAC emission for all constructs, short-circuit `AND`/`OR`, disambiguated block-shadowed names, and recursion-ready `PARAM`/`CALL`/`RETURN`.
5. **Code Optimization (`compiler/basic_blocks.py`, `compiler/cfg.py`, `compiler/optimizer.py`):** Leader-based basic blocks, dominator/loop CFGs, and 8 switchable passes (`constant_folding`, `local_constant_propagation`, `global_constant_propagation`, `copy_propagation`, DAG-based `cse`, safe `loop_invariant_code_motion`, liveness `dead_code_elimination`, and `peephole_vm_cleanup`) managed by `OptimizationManager`.
6. **Target Generation & Register VM (`compiler/target.py`, `compiler/virtual_machine.py`):** Custom register ISA, loop-extended linear-scan register allocation with spilling to frame memory, abstract instruction cost model, and `VirtualMachine` with call-frame stack, bounds checks, and typed `TAKE`/`SERVE` I/O.

---

## 4. Integration, CLI, and Streamlit IDE (Phase 8)

`compiler/pipeline.py` provides a single shared `compile_pipeline` / `execute_pipeline` backend used by both `main.py` and `app.py`, halting immediately on any phase failure without fabricating downstream outputs.

---

## 5. Known Limitations

- **`CONTINUE` Statement:** Omitted from CHAI v1.0 because it was not included in the approved Phase 1 grammar and Phase 2 lexer (`BREAK;` is supported).
- **Plain Monospace Editor in GUI:** `app.py` uses Streamlit's built-in `st.text_area` rather than a third-party syntax-highlighting widget to keep dependencies minimal.
- **No User-Defined Operator Overloading or OOP Subtype Polymorphism:** CHAI has no classes/inheritance; only built-in operator typing and `METHOD` parameter-type overloading are supported.
- **Abstract Cost Model:** `TargetProgram.estimated_cost` estimates static instruction cost rather than real hardware CPU timing.
