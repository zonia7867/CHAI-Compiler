# CHAI Language Specification

**Version:** 1.0 (Phase 1 Baseline)  
**Language:** CHAI — *Cooking and Algorithmic Instruction Language*  
**Tagline:** *"Where Every Program Becomes a Recipe."*

CHAI is a general-purpose, statically typed, imperative teaching programming language. Its culinary-themed keywords give programs a readable recipe structure while maintaining strict, unambiguous syntax and semantics suitable for a handwritten lexer, LL(1) recursive-descent parser, static semantic analyzer, Three-Address Code (TAC) generator, optimizer, and register-based virtual machine.

---

## 1. Program Structure and Entry Point

A CHAI source file is a single compilation unit consisting of:

1. Zero or more top-level function (`METHOD`) declarations.
2. **Exactly one** mandatory entry-point block: `RECIPE Main { ... }`.
3. Zero or more additional top-level `METHOD` declarations after `RECIPE Main`.

### Structural Rules

- **Mandatory Entry Point:** Every valid CHAI program must contain exactly one `RECIPE Main { ... }` block. Execution always begins at the first statement of `RECIPE Main` and terminates when `RECIPE Main` reaches its closing brace `}` (or executes `RETURN;`—see Section 9.5).
- **`Main` Identifier:** `RECIPE` is a reserved keyword, and the entry-point identifier must be spelled `Main` (case-sensitive). No `METHOD` may be named `Main`.
- **Top-Level Functions Outside `RECIPE Main`:** `METHOD` declarations appear **only at the top level**, outside `RECIPE Main`. Functions cannot be nested inside `RECIPE Main`, inside another `METHOD`, or inside control-flow blocks.
  - *Design Note (Refinement from Draft Snippet):* In the initial project rules snippet, `METHOD WHOLE add(...)` appeared inline inside `RECIPE Main`. Placing `METHOD` declarations at top level outside `RECIPE Main` eliminates runtime jump-over of function bodies, prevents implicit variable capture/closure ambiguity with `RECIPE Main`'s locals, and keeps activation records clean for TAC and VM execution.
- **Forward Calls and Mutual Recursion:** All top-level `METHOD` signatures are registered before method bodies and `RECIPE Main` are semantically checked, so a `METHOD` declared after `RECIPE Main` (or after its caller) may still be called freely.
- **No Top-Level Variables:** All `INGREDIENT` variable and array declarations must appear inside `RECIPE Main`, a `METHOD` body, or a `REPEAT` initializer. There are no global mutable variables.

### Minimal Program

```chai
RECIPE Main {
    SERVE("Hello CHAI!");
}
```

### Complete Program Example

```chai
METHOD WHOLE add(WHOLE a, WHOLE b) {
    RETURN a + b;
}

RECIPE Main {
    INGREDIENT WHOLE age = 20;
    INGREDIENT TEXT name = "Zonia";
    INGREDIENT BOOLEAN ready = TRUE;

    SET age = 21;
    SERVE("Hello CHAI!");
    SERVE("Age: ", age);
    TAKE(age);

    IF (age >= 18) {
        SERVE("Eligible");
    } OTHERWISE {
        SERVE("Not eligible");
    }

    CHOOSE (age) {
        CASE 1:
            SERVE("One");
            BREAK;
        DEFAULT:
            SERVE("Other");
    }

    REPEAT (INGREDIENT WHOLE i = 0; i < 5; SET i = i + 1) {
        SERVE(i);
    }

    WHILE (age > 0) {
        SET age = age - 1;
    }

    DO {
        SERVE("Once at least");
    } WHILE (FALSE);

    INGREDIENT WHOLE numbers[3] = {10, 20, 30};
    SERVE(numbers[0]);
    SET numbers[1] = 50;
    SERVE("Sum: ", add(numbers[0], numbers[1]));
    greet();
}

METHOD VOID greet() {
    SERVE("Welcome to CHAI!");
}
```

---

## 2. Lexical Structure

CHAI source files are UTF-8 encoded text, tokenized using maximal munch (longest match) with whitespace (`' '`, `'\t'`, `'\r'`, `'\n'`) acting as a token separator outside string/character literals and comments.

### 2.1 Case Sensitivity

CHAI is **case-sensitive**:
- All 27 reserved keywords are strictly **UPPERCASE** (e.g., `RECIPE`, `WHOLE`, `TRUE`).
- Identifiers such as `age`, `Age`, and `Main` are distinct. Writing `whole` or `if` produces an identifier, not a keyword.

### 2.2 Reserved Keywords

| Category | Keywords |
| :--- | :--- |
| Program & Functions | `RECIPE`, `METHOD`, `RETURN`, `VOID` |
| Variables & Assignment | `INGREDIENT`, `SET` |
| Data Types | `WHOLE`, `DECIMAL`, `LETTER`, `TEXT`, `BOOLEAN` |
| Boolean Literals | `TRUE`, `FALSE` |
| Conditionals | `IF`, `OTHERWISE`, `CHOOSE`, `CASE`, `DEFAULT`, `BREAK` |
| Loops | `REPEAT`, `WHILE`, `DO` |
| Input / Output | `TAKE`, `SERVE` |
| Logical Operators | `AND`, `OR`, `NOT` |

*(Total: 27 reserved keywords. No identifier may match any reserved keyword.)*

### 2.3 Identifiers

Identifiers name variables, arrays, parameters, and methods (plus the entry point `Main`).

- **Lexical rule:** `[A-Za-z_][A-Za-z0-9_]*`
- Must begin with an ASCII letter (`A`–`Z`, `a`–`z`) or underscore (`_`), followed by zero or more ASCII letters, digits (`0`–`9`), or underscores.
- Must not be a reserved keyword.

### 2.4 Literals

| Type | Token | Format | Examples | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `WHOLE` | `WHOLE_LIT` | `[0-9]+` | `0`, `42`, `2026` | Non-negative digits; negative values use unary `-` (e.g., `-5`). |
| `DECIMAL` | `DECIMAL_LIT` | `[0-9]+\.[0-9]+` | `0.0`, `3.14`, `100.25` | Must have at least one digit before and after `.`. |
| `LETTER` | `LETTER_LIT` | `'([^'\\\n\r]\|\\[ntr\\'\"0])'` | `'a'`, `'Z'`, `'\n'`, `'\''` | Exactly one character or escape sequence inside `'...'`. Empty `''` or multi-char `'ab'` is a lexical error. |
| `TEXT` | `TEXT_LIT` | `"([^"\\\n\r]\|\\[ntr\\'\"0])*"` | `""`, `"Hello"`, `"Line\n"` | Zero or more characters/escapes inside `"..."`. Unescaped newlines are illegal. |
| `BOOLEAN` | `TRUE` / `FALSE` | Exact keyword match | `TRUE`, `FALSE` | Reserved boolean literal keywords. |

**Supported Escape Sequences (in `LETTER` and `TEXT` literals):**
- `\n` (newline), `\t` (horizontal tab), `\r` (carriage return), `\\` (backslash), `\'` (single quote), `\"` (double quote), `\0` (null character).
- Any other `\x` escape sequence is a lexical error.

### 2.5 Comments

Comments are discarded by the lexer and produce no tokens:
- **Single-line comment:** `//` through the end of the current line (`\n`) or EOF.
- **Multi-line (block) comment:** `/*` through the next `*/`. Block comments do **not** nest. An unclosed `/*` reaching EOF is a lexical error.

### 2.6 Operators and Delimiters

- **Arithmetic operators:** `+`, `-`, `*`, `/`, `%`
- **Relational operators:** `>`, `<`, `>=`, `<=`, `==`, `!=`
- **Assignment operator:** `=`
- **Delimiters / Punctuation:** `(`, `)`, `{`, `}`, `[`, `]`, `;`, `,`, `:`

---

## 3. Data Types and Type Conversion

### 3.1 Primitive Types and `VOID`

| Type Keyword | Description | Default Value (when uninitialized) | Allowed Contexts |
| :--- | :--- | :--- | :--- |
| `WHOLE` | Signed 64-bit integer | `0` | Variables, arrays, parameters, returns |
| `DECIMAL` | IEEE-754 64-bit floating-point number | `0.0` | Variables, arrays, parameters, returns |
| `LETTER` | Single Unicode/ASCII character | `'\0'` | Variables, arrays, parameters, returns |
| `TEXT` | Immutable character string | `""` | Variables, arrays, parameters, returns |
| `BOOLEAN` | Truth value (`TRUE` or `FALSE`) | `FALSE` | Variables, arrays, parameters, returns |
| `VOID` | Absence of a return value | *(N/A)* | **`METHOD` return type only** |

- `VOID` cannot be used to declare an `INGREDIENT` variable, array, or `METHOD` parameter.

### 3.2 Type Compatibility and Numeric Conversion

CHAI is **statically and strongly typed**:

1. **Implicit Widening (`WHOLE` → `DECIMAL` only):**
   A `WHOLE` value widens automatically to `DECIMAL` whenever a `DECIMAL` is expected:
   - Binary arithmetic (`+`, `-`, `*`, `/`) where one operand is `WHOLE` and the other is `DECIMAL` yields `DECIMAL`.
   - Relational/equality comparisons (`<`, `<=`, `>`, `>=`, `==`, `!=`) between `WHOLE` and `DECIMAL` widen the `WHOLE` operand to `DECIMAL` and yield `BOOLEAN`.
   - Variable initialization (`INGREDIENT DECIMAL x = 5;`), assignment (`SET x = 5;`), function arguments (`f(5)` when parameter is `DECIMAL`), and `RETURN 5;` inside a `METHOD DECIMAL` widen `WHOLE` to `DECIMAL`.
2. **No Implicit Narrowing:**
   `DECIMAL` never implicitly converts to `WHOLE` (e.g., `INGREDIENT WHOLE x = 3.5;` is a static semantic error).
3. **No Boolean/Numeric or Text/Numeric Coercion:**
   - `BOOLEAN` does not convert to or from `WHOLE`/`DECIMAL`. Conditions in `IF`, `WHILE`, `DO-WHILE`, and `REPEAT` must strictly have type `BOOLEAN`.
   - Numbers, characters, and booleans do not implicitly convert to `TEXT` with `+` (use comma-separated arguments in `SERVE(...)` to print mixed types).

---

## 4. Operators, Precedence, and Associativity

Listed from **lowest** precedence (level 1) to **highest** precedence (level 9):

| Level | Operator(s) | Description | Associativity | Operand Types | Result Type |
| :---: | :--- | :--- | :--- | :--- | :--- |
| 1 | `OR` | Logical disjunction (short-circuit) | Left-to-right | `BOOLEAN`, `BOOLEAN` | `BOOLEAN` |
| 2 | `AND` | Logical conjunction (short-circuit) | Left-to-right | `BOOLEAN`, `BOOLEAN` | `BOOLEAN` |
| 3 | `NOT` | Logical negation (prefix) | Right-to-left | `BOOLEAN` | `BOOLEAN` |
| 4 | `==`, `!=` | Equality / inequality | Left-to-right | Matching types, or `WHOLE`/`DECIMAL` | `BOOLEAN` |
| 5 | `<`, `<=`, `>`, `>=` | Ordering comparison | Left-to-right | `WHOLE` / `DECIMAL` | `BOOLEAN` |
| 6 | `+`, `-` | Addition / string concat (`+`), subtraction (`-`) | Left-to-right | Numeric (`WHOLE`/`DECIMAL`), or `TEXT + TEXT` | Widened numeric, or `TEXT` |
| 7 | `*`, `/`, `%` | Multiplication, division, remainder | Left-to-right | `*`, `/`: numeric; `%`: `WHOLE` only | `*`, `/`: widened numeric; `%`: `WHOLE` |
| 8 | unary `-`, unary `+` | Arithmetic negation / identity (prefix) | Right-to-left | `WHOLE` or `DECIMAL` | Same as operand |
| 9 | `(expr)`, `id(args)`, `id[expr]` | Grouping, method call, array indexing | Left-to-right | Primary / Postfix | Expression / return / element type |

### Semantic Notes on Operators

- **Integer vs. Floating Division (`/`):** When both operands are `WHOLE`, `/` performs truncating integer division toward zero (e.g., `7 / 2 == 3`, `-7 / 2 == -3`). When either operand is `DECIMAL`, `/` performs floating-point division (e.g., `7.0 / 2 == 3.5`). Division or modulo by zero raises a runtime error.
- **Modulo (`%`):** Only defined for `WHOLE % WHOLE` (yields `WHOLE`). Using `%` with `DECIMAL` is a static semantic error.
- **Short-Circuit Evaluation:** For `a AND b`, if `a` evaluates to `FALSE`, `b` is not evaluated. For `a OR b`, if `a` evaluates to `TRUE`, `b` is not evaluated.
- **Logical `NOT` Precedence:** Placing `NOT` above `AND`/`OR` and below comparisons allows natural expressions like `NOT a > 5` (meaning `NOT (a > 5)`) as well as `a AND NOT b` and `NOT ready`.

---

## 5. Declarations, Assignments, and Arrays

### 5.1 Scalar Variable Declarations

```chai
INGREDIENT WHOLE count;           // Default-initialized to 0
INGREDIENT WHOLE age = 20;
INGREDIENT DECIMAL price = 19.99;
INGREDIENT DECIMAL ratio = 3;     // Widened WHOLE 3 -> DECIMAL 3.0
INGREDIENT LETTER grade = 'A';
INGREDIENT TEXT name = "Zonia";
INGREDIENT BOOLEAN ready = TRUE;
```

Syntax:
- `INGREDIENT <type> <identifier> ;`
- `INGREDIENT <type> <identifier> = <expr> ;`

### 5.2 Fixed-Size 1D Array Declarations

CHAI supports 1-dimensional fixed-size arrays of any of the five value types (`WHOLE`, `DECIMAL`, `LETTER`, `TEXT`, `BOOLEAN`).

```chai
INGREDIENT WHOLE scores[5];                    // {0, 0, 0, 0, 0}
INGREDIENT WHOLE numbers[3] = {10, 20, 30};
INGREDIENT TEXT herbs[2] = {"mint", "basil"};
```

Array Rules:
- **Array Size:** Must be a compile-time `WHOLE` literal strictly greater than `0` (`size >= 1`). Size `0` is a static semantic error.
- **Initializer List Length:** When `= { ... }` is provided, the number of initializer elements must **exactly match** the declared array size, and each element expression must be assignable to the array's element type (including `WHOLE` → `DECIMAL` widening).
- **Indexing:** Zero-based (`0` to `size - 1`). Index expression must have type `WHOLE`. Out-of-bounds access (`index < 0` or `index >= size`) is a runtime error in the VM.
- **Scalar-Only Functions:** Arrays cannot be passed directly as `METHOD` parameters or returned from a `METHOD`; pass individual elements such as `numbers[0]`.

### 5.3 Assignment (`SET`)

```chai
SET age = 21;
SET numbers[1] = 50;
SET numbers[i + 1] = numbers[i] * 2;
```

- Target `<lvalue>` must be a declared scalar variable (`SET id = expr;`) or an array element (`SET id[index] = expr;`).
- Assigning directly to an entire array name (`SET numbers = ...;`) or a `METHOD` name is a static semantic error.
- The RHS expression must be assignable to the target's type (exact match or `WHOLE` → `DECIMAL` widening).

---

## 6. Input and Output (`TAKE` and `SERVE`)

### 6.1 Output: `SERVE`

```chai
SERVE("Hello CHAI!");
SERVE("Age: ", age);
SERVE("Result: ", add(2, 3), "!");
SERVE();   // Prints a blank line
```

- `SERVE` accepts zero or more comma-separated expressions (`<arg_list_opt>`).
- Each argument must have a non-`VOID` value type (`WHOLE`, `DECIMAL`, `LETTER`, `TEXT`, or `BOOLEAN`).
- Arguments are evaluated left-to-right, converted to their display representation (`TRUE`/`FALSE` for `BOOLEAN`), concatenated in order without automatic separator spaces, and terminated with a newline `\n`.

### 6.2 Input: `TAKE`

```chai
TAKE(age);
TAKE(numbers[0]);
```

- `TAKE(<lvalue>);` reads input from standard input and stores the parsed value into the specified scalar variable or array element (`<lvalue>`).
- Input parsing is guided by the target's static type:
  - `WHOLE`: parses an integer token; invalid format raises a runtime error.
  - `DECIMAL`: parses a floating-point or integer token; invalid format raises a runtime error.
  - `LETTER`: reads a single character.
  - `TEXT`: reads a line/string value.
  - `BOOLEAN`: accepts `"TRUE"` or `"FALSE"` (exact or case-insensitive as defined by VM input handler; canonical `"TRUE"`/`"FALSE"`).

---

## 7. Control Flow Statements

### 7.1 `IF` and `OTHERWISE`

Braces `{ ... }` are **mandatory** on all `IF` and `OTHERWISE` blocks, except when `OTHERWISE` is immediately followed by `IF` (`OTHERWISE IF`) to form a chain.

```chai
IF (score >= 90) {
    SERVE("Grade A");
} OTHERWISE IF (score >= 75) {
    SERVE("Grade B");
} OTHERWISE {
    SERVE("Needs practice");
}
```

- Every condition `<expr>` must have static type `BOOLEAN`.
- Because braces are mandatory on `IF` bodies, there is **no dangling `OTHERWISE` ambiguity** anywhere in CHAI.

### 7.2 `CHOOSE` / `CASE` / `DEFAULT` / `BREAK`

```chai
CHOOSE (choice) {
    CASE 1:
        SERVE("Brewing Green Tea");
        BREAK;
    CASE 2:
        SERVE("Brewing Masala Chai");
        BREAK;
    DEFAULT:
        SERVE("Unknown selection");
}
```

**Switch Rules and Fall-Through Behavior:**
- **Selector Type:** The `CHOOSE (<expr>)` expression must evaluate to `WHOLE`, `LETTER`, or `BOOLEAN`. (`DECIMAL` and `TEXT` are disallowed in `CHOOSE`.)
- **Case Labels:** Each `CASE <case_literal>:` must use a constant literal (`WHOLE_LIT`, `- WHOLE_LIT`, `LETTER_LIT`, `TRUE`, or `FALSE`) matching the selector's exact static type. Duplicate `CASE` values within the same `CHOOSE` are a static semantic error.
- **No Implicit Fall-Through (`BREAK` Required):** CHAI strictly forbids implicit fall-through between `CASE` arms. Every `CASE` arm must end with an explicit `BREAK;` statement (or a `RETURN` statement exiting the enclosing `METHOD`/`RECIPE Main`). Omitting `BREAK;`/`RETURN` at the end of a `CASE` arm is a static semantic error.
- **`DEFAULT` Clause:** At most one `DEFAULT:` clause may appear, and it must appear **after** all `CASE` clauses. Ending `DEFAULT:` with `BREAK;` is permitted but optional.

---

## 8. Loops

### 8.1 `REPEAT` (For-Style Loop)

```chai
REPEAT (INGREDIENT WHOLE i = 0; i < 5; SET i = i + 1) {
    SERVE(i);
}
```

Syntax: `REPEAT ( <repeat_init> ; <repeat_cond> ; <repeat_update> ) <block>`

- `<repeat_init>` (optional): either `INGREDIENT <type> <id> = <expr>` (loop-scoped variable) or `SET <lvalue> = <expr>`, or empty.
- `<repeat_cond>` (optional): an expression of type `BOOLEAN`, evaluated before each iteration. If empty, defaults to `TRUE`.
- `<repeat_update>` (optional): `SET <lvalue> = <expr>`, executed after each iteration of `<block>` (unless exited via `BREAK` or `RETURN`).
- A variable declared in `<repeat_init>` is scoped to the `REPEAT` header and body block; it goes out of scope when the loop ends.

### 8.2 `WHILE` (Pre-Test Loop)

```chai
WHILE (age > 0) {
    SET age = age - 1;
}
```

- Condition `<expr>` must have type `BOOLEAN` and is evaluated before every iteration.

### 8.3 `DO ... WHILE` (Post-Test Loop)

```chai
DO {
    SERVE("Once at least");
} WHILE (FALSE);
```

- Notice the trailing semicolon `;` after `WHILE (<expr>)`.
- The body `<block>` executes once before `<expr>` (type `BOOLEAN`) is evaluated.

### 8.4 `BREAK` in Loops

- `BREAK;` immediately exits the innermost enclosing loop (`REPEAT`, `WHILE`, or `DO-WHILE`) or `CHOOSE` statement.
- Using `BREAK;` outside any loop or `CHOOSE` is a static semantic error.

---

## 9. Functions (`METHOD`) and `RETURN`

### 9.1 Declaration

```chai
METHOD WHOLE multiply(WHOLE x, WHOLE y) {
    RETURN x * y;
}

METHOD VOID greet(TEXT guest) {
    SERVE("Welcome, ", guest, "!");
}
```

- Syntax: `METHOD <return_type> <identifier> ( <param_list_opt> ) <block>`
- `<return_type>` may be `WHOLE`, `DECIMAL`, `LETTER`, `TEXT`, `BOOLEAN`, or `VOID`.
- Parameter types must be one of the 5 value types (`VOID` and arrays are not allowed as parameters).
- Parameter names within a single `METHOD` must be unique.
- Overloading is **not** supported: every `METHOD` in a program must have a distinct name, and no `METHOD` may be named `Main`.

### 9.2 Parameter Passing

- All arguments are passed **by value** (`WHOLE` arguments widen implicitly to `DECIMAL` when the parameter type is `DECIMAL`).

### 9.3 Method Calls

- **As an expression** (for non-`VOID` methods): `INGREDIENT WHOLE s = add(2, 3);`
- **As a statement** (for `VOID` or value-returning methods whose return value is ignored): `greet("Zonia");` or `add(2, 3);`
- Calling a `VOID` method inside an expression (e.g., `INGREDIENT WHOLE x = greet();` or `SERVE(greet());`) is a static semantic error.

### 9.4 `RETURN` Statement

- Inside a `VOID` `METHOD` or `RECIPE Main`: only bare `RETURN;` is allowed (or reaching the closing `}` implicitly returns). Returning a value (`RETURN 5;`) inside `VOID` or `RECIPE Main` is a static semantic error.
- Inside a non-`VOID` `METHOD`: `RETURN <expr>;` is required on every `RETURN`, and `<expr>` must be assignable to the declared return type (`WHOLE` → `DECIMAL` widening allowed). Bare `RETURN;` is a static semantic error.
- Every execution path through a non-`VOID` `METHOD` must end in a `RETURN <expr>;` statement (checked conservatively by static control-flow analysis).

---

## 10. Scope and Static Semantic Rules

### 10.1 Lexical Scoping Rules

1. **Program (Global Function) Scope:** Contains all top-level `METHOD` declarations and the `Main` entry point.
2. **Method / `Main` Scope:** Parameters of a `METHOD` belong to the method's top-level local scope (same scope level as variables declared directly inside the method body `{ ... }`, preventing a local variable from shadowing a parameter in the outer body).
3. **Block Scope:** Every `{ ... }` block (`IF`, `OTHERWISE`, `WHILE`, `DO`, standalone `{ ... }`, `REPEAT` body) introduces a nested lexical scope.
   - `REPEAT (INGREDIENT ...; ...; ...) { ... }` opens a loop scope enclosing the header variable and the loop body block.
   - Variables declared inside a block are visible from their point of declaration until the closing `}` of that block.
   - **Redeclaration in Same Scope:** Declaring two variables with the same name in the same scope is a static semantic error.
   - **Shadowing in Inner Scope:** Declaring a variable in an inner nested block with the same name as an outer block variable shadows the outer variable within that inner block (except a `METHOD`'s immediate body cannot redeclare its own parameter names).

### 10.2 Summary of Compile-Time Static Checks

The semantic analyzer enforces:
1. Exactly one `RECIPE Main` exists; no `METHOD` named `Main`; no duplicate `METHOD` names.
2. Every variable, array, and method is declared before use (with top-level `METHOD` signatures pre-registered for forward/mutual calls).
3. No `VOID` variables, arrays, or parameters.
4. Array sizes are positive `WHOLE` literals (`>= 1`); initializer list length equals array size; array indices have type `WHOLE`.
5. Assignment targets (`SET` and `TAKE`) are valid mutable scalar variables or array elements (not array names or `METHOD` names).
6. Strict type checking with `WHOLE` → `DECIMAL` widening only.
7. Condition expressions in `IF`, `WHILE`, `DO-WHILE`, and `REPEAT` have type `BOOLEAN`.
8. `CHOOSE` selector type is `WHOLE`, `LETTER`, or `BOOLEAN`; `CASE` literals match selector type and are unique; every `CASE` arm ends with `BREAK;` or `RETURN`; at most one `DEFAULT:` appears last.
9. `BREAK;` only appears inside a loop or `CHOOSE`.
10. `RETURN` matches enclosing `METHOD`/`Main` return type; non-`VOID` methods return a value on all control-flow paths.
