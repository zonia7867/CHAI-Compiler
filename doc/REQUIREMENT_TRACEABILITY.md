# CHAI Compiler — Requirement Traceability Matrix

| Requirement | Implementation File(s) | Test File(s) | Status |
| :--- | :--- | :--- | :--- |
| Language spec, `RECIPE Main`, 5 types + `VOID`, BNF, FIRST/FOLLOW, Chomsky, Mermaid | `docs/LANGUAGE_SPECIFICATION.md`, `docs/PHASE_1_LANGUAGE_DESIGN.md` | — | Implemented |
| Case-sensitive keywords, identifiers, literals, escapes, comments, longest match, EOF | `compiler/tokens.py`, `compiler/lexer.py`, `compiler/errors.py` | `tests/test_lexer.py` | Implemented |
| AST nodes + tree visualization, handwritten LL(1) parser, precedence, error recovery | `compiler/ast_nodes.py`, `compiler/parser.py` | `tests/test_parser.py` | Implemented |
| `CONTINUE` statement | — | — | Not implemented *(omitted in Phase 1 spec/Phase 2 lexer; `BREAK` is implemented)* |
| Educational `FIRST`/`FOLLOW`, `LL(1)`, Op-Precedence, Shift-Reduce, `LR(0)`/`SLR(1)`/`CLR(1)`/`LALR(1)` | `parsing_demos/*.py` | `tests/test_parsing_demos.py` | Implemented |
| Hierarchical symbol table & full static semantic checks | `compiler/symbol_table.py`, `compiler/semantic_analyzer.py` | `tests/test_semantic.py` | Implemented |
| Function overloading by parameter-type signature | `compiler/symbol_table.py`, `compiler/semantic_analyzer.py` | `tests/test_semantic.py`, `tests/test_integration.py` | Implemented |
| User-defined operator overloading / OOP subtype polymorphism | — | — | Not implemented *(documented limitation; no classes/inheritance)* |
| S/L-attributed SDDs, dependency graphs, SDT actions | `compiler/sdd_sdt.py` | `tests/test_sdd_sdt_dag.py` | Implemented |
| Basic-block expression DAG | `compiler/dag.py` | `tests/test_sdd_sdt_dag.py`, `tests/test_optimizer.py` | Implemented |
| TAC generation (all constructs, short-circuit `AND`/`OR`, recursion) | `compiler/tac.py` | `tests/test_tac.py` | Implemented |
| Basic blocks, CFG, 8 switchable optimization passes, `OptimizationManager` | `compiler/basic_blocks.py`, `compiler/cfg.py`, `compiler/optimizer.py` | `tests/test_optimizer.py` | Implemented |
| Custom register ISA, linear-scan allocator + spilling, cost model | `compiler/target.py` | `tests/test_target.py` | Implemented |
| Custom register VM (no `eval`/`exec`), bounds/div0/input/call checks | `compiler/virtual_machine.py` | `tests/test_vm.py`, `tests/test_integration.py` | Implemented |
| Shared pipeline, CLI (`main.py`), Streamlit IDE (`app.py`), 7 examples, full docs | `compiler/pipeline.py`, `main.py`, `app.py`, `examples/*.chai`, `docs/*.md` | `tests/test_integration.py` | Implemented *(GUI uses plain `st.text_area` editor)* |
