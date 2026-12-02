# Phase 5: Intermediate Code Generation (Three-Address Code)

This document describes CHAI's Three-Address Code (TAC) instruction set (`compiler/tac.py`), AST-to-TAC translation rules, short-circuit logical evaluation, function-call conventions, and concrete source-to-TAC examples.

---

## 1. TAC Representation (`compiler/tac.py`)

Each instruction is represented as a `TACInstruction(op, arg1, arg2, result)` inside a `TACProgram`:

- **Temporaries:** `t1`, `t2`, ... generated sequentially across expressions and conditions.
- **Labels:** `L1`, `L2`, ... generated sequentially for branches, loops, short-circuiting, and `CHOOSE` dispatch.
- **Block-Scoped Shadowing Disambiguation:** Variables in nested blocks with identical names receive distinct TAC names (`x`, `x_2`, ...) using `SemanticResult.resolved_symbols`.

### Instruction Set Summary

| Category | Instruction(s) | Meaning |
| :--- | :--- | :--- |
| Assignment & Widening | `ASSIGN`, `WIDEN` | `x = y`; `t1 = WIDEN x` (`WHOLE` → `DECIMAL`) |
| Arithmetic & Unary | `+`, `-`, `*`, `/`, `%`, `UNARY -`, `UNARY +`, `NOT` | Standard 3-address and unary operations |
| Relational | `<`, `<=`, `>`, `>=`, `==`, `!=` | Boolean comparison into temporary |
| Control Flow | `LABEL`, `GOTO`, `IF_TRUE`, `IF_FALSE` | Unconditional & conditional jumps |
| Functions | `FUNC_BEGIN`, `PARAM_DEF`, `PARAM`, `CALL`, `RETURN`, `FUNC_END` | Call setup, entry/exit, return |
| Arrays | `ALLOC_ARR`, `ARRAY_LOAD`, `ARRAY_STORE` | Fixed-size array allocation, element read/write |
| I/O | `READ`, `WRITE`, `WRITE_NL` | `TAKE` typed input and `SERVE` output |

---

## 2. Short-Circuit Evaluation & Function-Call Conventions

- **Short-Circuit `AND` / `OR`:**
  - `a AND b` evaluates `a`; if `IF_FALSE`, jumps to `L_false` and assigns `FALSE` without evaluating `b`.
  - `a OR b` evaluates `a`; if `IF_TRUE`, jumps to `L_true` and assigns `TRUE` without evaluating `b`.
- **Function-Call Convention (Recursion-Ready):**
  - **Entry/Exit:** Every function starts with `FUNC_BEGIN <mangled_name>`, declares its parameters in order with `PARAM_DEF <name>`, and ends with `RETURN` + `FUNC_END <mangled_name>`. (`RECIPE Main` is emitted first as `FUNC_BEGIN Main`.)
  - **Call Site:** Arguments are evaluated left-to-right (with `WIDEN` inserted if `WHOLE` → `DECIMAL`), pushed via `PARAM <val>`, and invoked via `t_k = CALL <mangled_name>, <argc>` (or `CALL <mangled_name>, <argc>` for `CallStmt`).
  - **Recursion Support:** Because each call creates a fresh activation frame in the Phase 6 VM holding its own `PARAM_DEF` bindings and local variables, direct and mutual recursion work naturally.
- **`CONTINUE` Note:** `BREAK` emits `GOTO <loop_or_choose_end_label>`; `CONTINUE` is omitted because it is not part of the approved Phase 1/2 language.

---

## 3. Source-to-TAC Examples for Major Constructs

### 3.1 Declarations, Arithmetic, and `WHOLE` → `DECIMAL` Widening

```chai
RECIPE Main {
    INGREDIENT WHOLE b = 10;
    INGREDIENT DECIMAL c = b + 2.5;
}
```

```text
FUNC_BEGIN Main
  b = 10
  t1 = WIDEN b
  t2 = t1 + 2.5
  c = t2
  RETURN
FUNC_END Main
```

### 3.2 Short-Circuit `AND` and `IF` / `OTHERWISE`

```chai
RECIPE Main {
    INGREDIENT WHOLE age = 20;
    INGREDIENT BOOLEAN ready = TRUE;
    IF (age >= 18 AND ready) {
        SERVE("Eligible");
    } OTHERWISE {
        SERVE("Not eligible");
    }
}
```

```text
FUNC_BEGIN Main
  age = 20
  ready = TRUE
  t2 = age >= 18
  IF_FALSE t2 GOTO L1
  t1 = ready
  GOTO L2
LABEL L1:
  t1 = FALSE
LABEL L2:
  IF_FALSE t1 GOTO L3
  WRITE "Eligible"
  WRITE_NL
  GOTO L4
LABEL L3:
  WRITE "Not eligible"
  WRITE_NL
LABEL L4:
  RETURN
FUNC_END Main
```

### 3.3 `CHOOSE` / `CASE` / `DEFAULT` / `BREAK`

```chai
RECIPE Main {
    INGREDIENT WHOLE x = 1;
    CHOOSE (x) {
        CASE 1:
            SERVE("one");
            BREAK;
        DEFAULT:
            SERVE("other");
    }
}
```

```text
FUNC_BEGIN Main
  x = 1
  t1 = x == 1
  IF_TRUE t1 GOTO L1
  GOTO L2
LABEL L1:
  WRITE "one"
  WRITE_NL
  GOTO L3
LABEL L2:
  WRITE "other"
  WRITE_NL
LABEL L3:
  RETURN
FUNC_END Main
```

### 3.4 `REPEAT`, `WHILE`, and `DO ... WHILE` Loops

```chai
RECIPE Main {
    REPEAT (INGREDIENT WHOLE i = 0; i < 3; SET i = i + 1) {
        SERVE(i);
    }
}
```

```text
FUNC_BEGIN Main
  i = 0
LABEL L1:
  t1 = i < 3
  IF_FALSE t1 GOTO L2
  WRITE i
  WRITE_NL
  t2 = i + 1
  i = t2
  GOTO L1
LABEL L2:
  RETURN
FUNC_END Main
```

### 3.5 Functions (with Recursion), Arrays, and I/O

```chai
METHOD WHOLE fact(WHOLE n) {
    IF (n <= 1) {
        RETURN 1;
    }
    RETURN n * fact(n - 1);
}

RECIPE Main {
    INGREDIENT WHOLE nums[2] = {10, 20};
    TAKE(nums[0]);
    SERVE(fact(nums[0]));
}
```

```text
FUNC_BEGIN Main
  ALLOC_ARR nums[2] : WHOLE
  nums[0] = 10
  nums[1] = 20
  READ t1 : WHOLE
  nums[0] = t1
  t2 = nums[0]
  PARAM t2
  t3 = CALL fact__WHOLE, 1
  WRITE t3
  WRITE_NL
  RETURN
FUNC_END Main
FUNC_BEGIN fact__WHOLE
  PARAM_DEF n
  t4 = n <= 1
  IF_FALSE t4 GOTO L1
  RETURN 1
LABEL L1:
  t5 = n - 1
  PARAM t5
  t6 = CALL fact__WHOLE, 1
  t7 = n * t6
  RETURN t7
FUNC_END fact__WHOLE
```
