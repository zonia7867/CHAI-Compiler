# CHAI Compiler — Presentation & Demo Outline

1. **Title & Motivation (1 min):** CHAI (*Cooking and Algorithmic Instruction Language*) — *"Where Every Program Becomes a Recipe."* Goal: build a complete, transparent 7-phase teaching compiler in Python without `eval()`/`exec()`.
2. **Language Design & Grammar (2 min):** Show `RECIPE Main`, top-level `METHOD`s, 5 types + `VOID`, mandatory `{ ... }` blocks eliminating dangling `OTHERWISE`, and LL(1) verification (`docs/PHASE_1_LANGUAGE_DESIGN.md`).
3. **Frontend: Lexer, Parser & Educational Demos (3 min):**
   - Demonstrate `Token` stream, AST tree (`compiler/ast_nodes.py`), and panic-mode recovery.
   - Highlight `parsing_demos/lr_parsers.py` comparing `SLR(1)` vs `CLR(1)`/`LALR(1)` core merging.
4. **Semantic Analysis, SDD/SDT & DAG (2 min):**
   - Show hierarchical `SymbolTable`, `WHOLE -> DECIMAL` widening, method overloading, `CHOOSE` no-fall-through enforcement, and `BasicBlockDAG` sharing.
5. **TAC & Optimization Pipeline (3 min):**
   - Run `examples/comprehensive_kitchen.chai` in the Streamlit IDE (`app.py`), toggling passes in `OptimizationManager` and inspecting Basic Blocks, CFG Mermaid output, and before/after TAC counts.
6. **Target Code & Custom Register VM (3 min):**
   - Show linear-scan register allocation (and spilling at `--regs 2`), abstract instruction cost, VM execution trace, and runtime error safety (division by zero, array bounds).
7. **Testing & Q&A (1 min):** Present full `pytest -v` results and `docs/REQUIREMENT_TRACEABILITY.md`.
