# CHAI Compiler — Testing & QA Report

**Last Run Date:** 2026-12-01  
**Python / Test Runner:** Python 3.13.0, `pytest 9.2.0` (in `.venv`)

---

## 1. Automated Test Suite (`pytest -v`)

Command: `.\.venv\Scripts\python.exe -m pytest -v`  
Result: **146 passed, 0 failed** in `0.89s`.

| Test File | Passed | Coverage Summary |
| :--- | :---: | :--- |
| `tests/test_lexer.py` | 30 | All 27 case-sensitive keywords, identifiers, `WHOLE`/`DECIMAL`/`LETTER`/`TEXT`/`BOOLEAN` literals, escapes, longest-match operators, comments, CRLF/LF positions, `EOF`, and lexical errors |
| `tests/test_parser.py` | 15 | All CHAI constructs, 9-level precedence/associativity, unambiguous nested `IF`/`OTHERWISE`, arrays/methods, AST tree formatting, syntax errors, and panic-mode recovery |
| `tests/test_parsing_demos.py` | 8 | Iterative `FIRST`/`FOLLOW`, `LL(1)` table + `FIRST/FIRST` & `FIRST/FOLLOW` conflicts, operator-precedence matrix, shift-reduce trace, and `LR(0)`/`SLR(1)`/`CLR(1)`/`LALR(1)` builders & traces |
| `tests/test_semantic.py` | 47 | Scope nesting/shadowing, forward/mutual recursion, parameter-type overloading, `WHOLE` → `DECIMAL` widening, and 42 negative semantic/type/array/`CHOOSE`/`BREAK`/`RETURN` error cases |
| `tests/test_sdd_sdt_dag.py` | 6 | S-attributed & L-attributed SDDs, Kahn topological dependency graphs, SDT actions, and `BasicBlockDAG` sharing/commutativity/reassignment |
| `tests/test_tac.py` | 8 | Declarations, widening, short-circuit `AND`/`OR`, nested `IF`, `CHOOSE`, loops, recursive/overloaded calls, arrays, shadowing, `TAKE`/`SERVE`, and semantic gating |
| `tests/test_optimizer.py` | 10 | Basic blocks, CFG/dominators/loops, all 8 individual passes, and `OptimizationManager` toggles |
| `tests/test_target.py` | 4 | Target ISA emission, linear-scan register spilling (`num_registers=2`), cost reduction, and unsupported TAC errors |
| `tests/test_vm.py` | 9 | Target VM execution, div/mod by zero, array bounds, invalid typed `TAKE` inputs, undefined function, and step-limit protection |
| `tests/test_integration.py` | 9 | Optimized vs unoptimized vs spilled VM output equivalence, runtime errors, CLI flags (`--tokens`, `--ast`, `--tac`, `--optimized-tac`, `--target`, `--run`), pipeline stage-stopping, and all 7 `examples/*.chai` programs |

---

## 2. CLI & Example Execution Checks

All 7 files in `examples/` were executed via `.\.venv\Scripts\python.exe main.py <file>` and exited with code `0`:
- `examples/hello.chai` → printed `Hello CHAI!`, `Tea: Masala Chai | Cups: 3 | Temp: 98.5`, `Grade: A | Ready: TRUE`.
- `examples/arithmetic_io.chai` (with piped `10`, `3`) → printed `Sum: 13`, `Diff: 7`, `Prod: 30`, `Int Quot: 3 | Mod: 1`, `Decimal Avg: 6.5`.
- `examples/conditionals.chai` → printed `Tier: Silver`, `Bonus: Distinction!`.
- `examples/choose_case.chai` → printed `Selected: Cardamom Chai`.
- `examples/loops.chai` → printed `REPEAT` (`1..3`), `WHILE` (`3..1`), `DO-WHILE` (`1..2`).
- `examples/functions_arrays.chai` → printed `Array sum: 105`, `Factorial(5): 120`, `Overloaded DECIMAL combine: 5.5`.
- `examples/comprehensive_kitchen.chai` → printed `Welcome to CHAI House`, `10% discount applied!`, `Top item: Special Saffron Chai`, `Subtotal: 360 | Final Bill: 324.0`.

---

## 3. Streamlit GUI Verification

- `.\.venv\Scripts\python.exe -m py_compile app.py` → exited `0`.
- `.\.venv\Scripts\python.exe -m streamlit --version` → `Streamlit, version 1.67.0`.
- `.\.venv\Scripts\python.exe -c "import app; ..."` → imported cleanly and detected all 7 examples.
- *Limitation:* Streamlit's headless `AppTest` runner hung inside the sandboxed Windows environment, so interactive browser rendering should be launched directly by the user with `.\.venv\Scripts\python.exe -m streamlit run app.py`.
