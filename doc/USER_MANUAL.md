# CHAI Compiler User Manual

## 1. Writing a CHAI Program

Every CHAI file must contain **one** `RECIPE Main { ... }` entry point and zero or more top-level `METHOD` declarations outside `RECIPE Main`:

```chai
METHOD WHOLE doubleIt(WHOLE n) {
    RETURN n * 2;
}

RECIPE Main {
    INGREDIENT WHOLE x = 5;
    SERVE("Double: ", doubleIt(x));
}
```

For complete syntax, operator precedence, and type rules, see [LANGUAGE_SPECIFICATION.md](LANGUAGE_SPECIFICATION.md).

---

## 2. Using the CLI (`main.py`)

| Command | Purpose |
| :--- | :--- |
| `python main.py examples/hello.chai` | Compile (with optimizations) and run in the VM |
| `python main.py examples/hello.chai --tokens` | Print token stream |
| `python main.py examples/hello.chai --ast` | Print formatted AST tree |
| `python main.py examples/hello.chai --tac` | Print unoptimized TAC |
| `python main.py examples/hello.chai --optimized-tac` | Print optimized TAC |
| `python main.py examples/hello.chai --target` | Print target VM instructions and estimated cost |
| `python main.py examples/hello.chai --no-optimize --run` | Disable optimization passes and execute |
| `python main.py examples/hello.chai --regs 2 --run` | Force linear-scan register spilling (`1..6` regs) |

If an example uses `TAKE(...)` (such as `examples/arithmetic_io.chai`), enter each requested value on standard input and press Enter.

---

## 3. Using the Streamlit Mini-IDE (`app.py`)

1. Launch with `streamlit run app.py` (or `.\.venv\Scripts\python.exe -m streamlit run app.py`).
2. **Load Example:** Select a file from the sidebar dropdown and click **Load Example**.
3. **TAKE() Input Lines:** Enter one line per `TAKE(...)` statement in the right-hand input box before running.
4. **Optimization & Registers:** Toggle individual passes or adjust the **Allocatable Registers** slider in the sidebar.
5. **Compile / Run / Compile & Run:** Inspect the **7-Phase Compiler Pipeline** status bar and the 11 tabs (`Output`, `Tokens`, `AST`, `Symbol Table & Semantics`, `TAC`, `Basic Blocks`, `CFG`, `Optimized TAC`, `Target Code`, `Execution Trace`, `Errors`).
6. **Editor Note:** The editor uses Streamlit's built-in monospace `st.text_area` (no external Ace/Monaco dependency) to keep installation lightweight.
