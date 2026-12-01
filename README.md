# CHAI Compiler

**Cooking and Algorithmic Instruction Language**  
*"Where Every Program Becomes a Recipe."*

CHAI is a general-purpose, statically typed teaching compiler written in Python 3.11+, featuring a handwritten lexer, LL(1) recursive-descent parser, hierarchical symbol table and semantic analyzer, Three-Address Code (TAC) generator, 8 switchable TAC optimization passes, a linear-scan register allocator, a custom register-based Virtual Machine, educational parsing/SDD/DAG modules, a CLI (`main.py`), and a Streamlit mini-IDE (`app.py`).

---

## Key Features

- **5 Value Types + `VOID`:** `WHOLE`, `DECIMAL`, `LETTER`, `TEXT`, `BOOLEAN`, and `VOID` (return type only), with `WHOLE` → `DECIMAL` implicit widening.
- **Control Flow & Loops:** `IF` / `OTHERWISE IF` / `OTHERWISE` (mandatory `{ ... }` blocks), `CHOOSE` / `CASE` / `DEFAULT` / `BREAK` (no implicit fall-through), `REPEAT`, `WHILE`, and `DO ... WHILE`.
- **Functions & Arrays:** Top-level `METHOD` declarations (recursion, mutual recursion, parameter-type overloading) and 1D fixed-size arrays.
- **I/O & Comments:** `TAKE(...)` typed input, `SERVE(...)` output, `//` single-line and non-nesting `/* ... */` block comments.
- **Full 7-Phase Pipeline:** Lexer → LL(1) Parser/AST → Semantic Analyzer → TAC → Basic Blocks/CFG/8-Pass Optimizer → Linear-Scan Target Generator → Custom Register VM (no `eval()` or `exec()`).
- **Educational Modules:** `parsing_demos/` (`FIRST`/`FOLLOW`, `LL(1)`, operator precedence, shift-reduce, `LR(0)`/`SLR(1)`/`CLR(1)`/`LALR(1)`), `compiler/sdd_sdt.py`, and `compiler/dag.py`.

---

## Installation

```powershell
# 1. Create and activate virtual environment (if not already created)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt
```

---

## Running CHAI Programs

### CLI (`main.py`)

```powershell
# Compile and run a CHAI program
python main.py examples/hello.chai

# Inspect intermediate compiler stages
python main.py examples/comprehensive_kitchen.chai --tokens --ast --tac --optimized-tac --target --run

# Run without TAC optimization
python main.py examples/loops.chai --no-optimize --run
```

### Streamlit Mini-IDE (`app.py`)

```powershell
streamlit run app.py
```

---

## Project Structure

```text
CHAI-Compiler/
├── main.py                  # CLI entry point (shared pipeline)
├── app.py                   # Streamlit mini-IDE (shared pipeline)
├── requirements.txt
├── README.md
├── compiler/                # Core 7-phase compiler & VM
│   ├── tokens.py, lexer.py, errors.py
│   ├── ast_nodes.py, parser.py
│   ├── symbol_table.py, semantic_analyzer.py, sdd_sdt.py, dag.py
│   ├── tac.py, basic_blocks.py, cfg.py, optimizer.py
│   ├── target.py, virtual_machine.py, pipeline.py
├── parsing_demos/           # Standalone educational parsers
│   ├── first_follow.py, ll1.py, operator_precedence.py
│   ├── shift_reduce.py, lr_parsers.py
├── examples/                # Executable .chai sample programs
├── tests/                   # pytest unit & integration suites
└── docs/                    # Specifications, phase docs, manuals & audit
```

---

## Running Tests

```powershell
pytest -v
```
