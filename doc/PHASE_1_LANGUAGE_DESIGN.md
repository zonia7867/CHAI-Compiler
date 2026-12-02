# Phase 1: CHAI Language Design & Formal Grammar Analysis

This document presents the formal context-free grammar for CHAI, grammar transformations for predictive parsing, complete `FIRST` and `FOLLOW` sets, LL(1) verification, ambiguity resolution, Chomsky hierarchy classification, compiler architecture, and requirement verification.

---

## 1. Compiler Architecture

The CHAI compiler follows a classic multi-phase architecture from source text to custom register-based Virtual Machine execution:

```mermaid
flowchart TD
    SRC["CHAI Source Code (.chai)"] --> LEX["Lexer (Handwritten Scanner)"]
    LEX -->|"Token Stream"| PAR["Parser (LL(1) Recursive Descent)"]
    PAR -->|"Abstract Syntax Tree (AST)"| SEM["Semantic Analyzer"]
    SEM <-->|"Lookup / Insert Scopes & Types"| SYM["Symbol Table"]
    SEM -->|"Validated & Typed AST"| TAC["Three-Address Code (TAC) Generator"]
    TAC -->|"IR Instructions"| OPT["Optimizer (Constant Folding, Copy Prop, DCE)"]
    OPT -->|"Optimized TAC"| TGT["Target Code Generator"]
    TGT -->|"Register VM Bytecode / Instructions"| VM["Register-Based Virtual Machine"]
    IN["User Input (TAKE)"] --> VM
    VM --> OUT["Program Output (SERVE)"]

    LEX -.->|"Lexical Errors"| ERR["Compiler Diagnostics & Error Handler"]
    PAR -.->|"Syntax Errors"| ERR
    SEM -.->|"Semantic Errors"| ERR
    VM -.->|"Runtime Errors"| ERR
```

---

## 2. Terminal Alphabet

Tokens emitted by the lexer (comments and whitespace are skipped):

- **Keywords (27):** `RECIPE`, `METHOD`, `RETURN`, `VOID`, `INGREDIENT`, `SET`, `WHOLE`, `DECIMAL`, `LETTER`, `TEXT`, `BOOLEAN`, `TRUE`, `FALSE`, `IF`, `OTHERWISE`, `CHOOSE`, `CASE`, `DEFAULT`, `BREAK`, `REPEAT`, `WHILE`, `DO`, `TAKE`, `SERVE`, `AND`, `OR`, `NOT`
- **Identifier & Literals:** `IDENTIFIER`, `WHOLE_LIT`, `DECIMAL_LIT`, `LETTER_LIT`, `TEXT_LIT`
- **Operators:** `+`, `-`, `*`, `/`, `%`, `>`, `<`, `>=`, `<=`, `==`, `!=`, `=`
- **Delimiters:** `(`, `)`, `{`, `}`, `[`, `]`, `;`, `,`, `:`
- **End of Input:** `EOF`

---

## 3. Complete Formal BNF Grammar (LL(1) Predictive Form)

This is the complete, left-factored, left-recursion-eliminated BNF grammar used directly by the handwritten recursive-descent parser. Non-terminals are written in `<angle_brackets>`, terminals in `UPPERCASE` or `"quoted"`.

```bnf
(* --- Program Structure --- *)
<program>          ::= <method_decl_list> <main_recipe> <method_decl_list> EOF

<method_decl_list> ::= <method_decl> <method_decl_list>
                     | ε

<method_decl>      ::= METHOD <return_type> IDENTIFIER "(" <param_list_opt> ")" <block>

<main_recipe>      ::= RECIPE IDENTIFIER <block>
                       (* Parser/semantic check enforces IDENTIFIER.lexeme == "Main" *)

<return_type>      ::= VOID
                     | <type>

<type>             ::= WHOLE
                     | DECIMAL
                     | LETTER
                     | TEXT
                     | BOOLEAN

<param_list_opt>   ::= <param_list>
                     | ε

<param_list>       ::= <param> <param_list_tail>

<param_list_tail>  ::= "," <param> <param_list_tail>
                     | ε

<param>            ::= <type> IDENTIFIER

(* --- Blocks & Statements --- *)
<block>            ::= "{" <stmt_list> "}"

<stmt_list>        ::= <stmt> <stmt_list>
                     | ε

<stmt>             ::= <var_decl>
                     | <assign_stmt>
                     | <serve_stmt>
                     | <take_stmt>
                     | <if_stmt>
                     | <choose_stmt>
                     | <repeat_stmt>
                     | <while_stmt>
                     | <do_while_stmt>
                     | <return_stmt>
                     | <break_stmt>
                     | <block>
                     | <call_stmt>

(* --- Declarations & Assignments --- *)
<var_decl>         ::= INGREDIENT <type> IDENTIFIER <var_decl_tail> ";"

<var_decl_tail>    ::= "[" WHOLE_LIT "]" <array_init_opt>
                     | <scalar_init_opt>

<array_init_opt>   ::= "=" "{" <expr_list> "}"
                     | ε

<scalar_init_opt>  ::= "=" <expr>
                     | ε

<assign_stmt>      ::= SET <lvalue> "=" <expr> ";"

<lvalue>           ::= IDENTIFIER <lvalue_tail>

<lvalue_tail>      ::= "[" <expr> "]"
                     | ε

(* --- Input / Output --- *)
<serve_stmt>       ::= SERVE "(" <arg_list_opt> ")" ";"

<take_stmt>        ::= TAKE "(" <lvalue> ")" ";"

(* --- Conditionals --- *)
<if_stmt>          ::= IF "(" <expr> ")" <block> <else_opt>

<else_opt>         ::= OTHERWISE <else_body>
                     | ε

<else_body>        ::= <if_stmt>
                     | <block>

<choose_stmt>      ::= CHOOSE "(" <expr> ")" "{" <case_list> <default_opt> "}"

<case_list>        ::= <case_clause> <case_list>
                     | ε

<case_clause>      ::= CASE <case_literal> ":" <stmt_list>

<case_literal>     ::= WHOLE_LIT
                     | "-" WHOLE_LIT
                     | LETTER_LIT
                     | TRUE
                     | FALSE

<default_opt>      ::= DEFAULT ":" <stmt_list>
                     | ε

(* --- Loops --- *)
<repeat_stmt>      ::= REPEAT "(" <repeat_init> ";" <repeat_cond> ";" <repeat_update> ")" <block>

<repeat_init>      ::= INGREDIENT <type> IDENTIFIER "=" <expr>
                     | SET <lvalue> "=" <expr>
                     | ε

<repeat_cond>      ::= <expr>
                     | ε

<repeat_update>    ::= SET <lvalue> "=" <expr>
                     | ε

<while_stmt>       ::= WHILE "(" <expr> ")" <block>

<do_while_stmt>    ::= DO <block> WHILE "(" <expr> ")" ";"

(* --- Jump & Call Statements --- *)
<return_stmt>      ::= RETURN <return_expr_opt> ";"

<return_expr_opt>  ::= <expr>
                     | ε

<break_stmt>       ::= BREAK ";"

<call_stmt>        ::= IDENTIFIER "(" <arg_list_opt> ")" ";"

<arg_list_opt>     ::= <expr_list>
                     | ε

<expr_list>        ::= <expr> <expr_list_tail>

<expr_list_tail>   ::= "," <expr> <expr_list_tail>
                     | ε

(* --- Expressions (Precedence & Associativity Encoded) --- *)
<expr>             ::= <or_expr>

<or_expr>          ::= <and_expr> <or_expr_tail>

<or_expr_tail>     ::= OR <and_expr> <or_expr_tail>
                     | ε

<and_expr>         ::= <not_expr> <and_expr_tail>

<and_expr_tail>    ::= AND <not_expr> <and_expr_tail>
                     | ε

<not_expr>         ::= NOT <not_expr>
                     | <eq_expr>

<eq_expr>          ::= <rel_expr> <eq_expr_tail>

<eq_expr_tail>     ::= "==" <rel_expr> <eq_expr_tail>
                     | "!=" <rel_expr> <eq_expr_tail>
                     | ε

<rel_expr>         ::= <add_expr> <rel_expr_tail>

<rel_expr_tail>    ::= "<" <add_expr> <rel_expr_tail>
                     | "<=" <add_expr> <rel_expr_tail>
                     | ">" <add_expr> <rel_expr_tail>
                     | ">=" <add_expr> <rel_expr_tail>
                     | ε

<add_expr>         ::= <mul_expr> <add_expr_tail>

<add_expr_tail>    ::= "+" <mul_expr> <add_expr_tail>
                     | "-" <mul_expr> <add_expr_tail>
                     | ε

<mul_expr>         ::= <unary_expr> <mul_expr_tail>

<mul_expr_tail>    ::= "*" <unary_expr> <mul_expr_tail>
                     | "/" <unary_expr> <mul_expr_tail>
                     | "%" <unary_expr> <mul_expr_tail>
                     | ε

<unary_expr>       ::= "-" <unary_expr>
                     | "+" <unary_expr>
                     | <primary>

<primary>          ::= IDENTIFIER <id_postfix>
                     | WHOLE_LIT
                     | DECIMAL_LIT
                     | LETTER_LIT
                     | TEXT_LIT
                     | TRUE
                     | FALSE
                     | "(" <expr> ")"

<id_postfix>       ::= "(" <arg_list_opt> ")"
                     | "[" <expr> "]"
                     | ε
```

---

## 4. Ambiguity Resolution

### 4.1 The Dangling `ELSE` (`OTHERWISE`) Problem

In languages like C or Pascal where braces around single-statement `if` bodies are optional:

```text
IF (c1) IF (c2) stmt1 OTHERWISE stmt2
```

There are two valid parse trees: associating `OTHERWISE stmt2` with the inner `IF (c2)` or with the outer `IF (c1)`.

#### How CHAI Resolves It (By Design)

CHAI **eliminates the dangling `OTHERWISE` ambiguity structurally** by making `{ ... }` braces **mandatory** for every `IF` body and every terminal `OTHERWISE` body (`OTHERWISE IF` chains are permitted because the chained `IF` also has mandatory braces):

- `IF (c1) { IF (c2) { s1 } } OTHERWISE { s2 }` → `OTHERWISE` is outside the outer `{ ... }`, so it binds unambiguously to `IF (c1)`.
- `IF (c1) { IF (c2) { s1 } OTHERWISE { s2 } }` → `OTHERWISE` is inside the outer `{ ... }`, so it binds unambiguously to `IF (c2)`.
- `IF (c1) { s1 } OTHERWISE IF (c2) { s2 } OTHERWISE { s3 }` → `IF (c1)` already has its `OTHERWISE`, so the second `OTHERWISE` binds unambiguously to `IF (c2)`.

*(Note for completeness: if braces were optional, disambiguation would require splitting `<stmt>` into `<matched_stmt>` and `<unmatched_stmt>`, which is unnecessary in CHAI because `<block>` is mandatory.)*

### 4.2 Expression Precedence and Associativity Ambiguity

A naive ambiguous expression grammar:

```bnf
<expr> ::= <expr> "+" <expr> | <expr> "*" <expr> | IDENTIFIER
```

allows two parse trees for `a + b * c` and two parse trees for `a - b - c`. CHAI resolves this by stratifying expressions into 9 precedence levels (`<or_expr>` down to `<primary>`), giving `*`/`/`/`%` tighter binding than `+`/`-`, and enforcing left-associativity iteratively in the parser (via `<..._tail>` rules converted to `while` loops when building left-associative AST nodes).

### 4.3 `CHOOSE` / `CASE` Fall-Through Policy

Implicit fall-through in C-style `switch` statements is a well-known source of bugs. CHAI defines **no implicit fall-through**:

- Syntactically, each `<case_clause>` is `CASE <case_literal> ":" <stmt_list>`.
- Semantically (enforced by static control-flow validation in the semantic analyzer), every `CASE` arm **must terminate** with `BREAK;` or `RETURN` (and control cannot fall off the end of a `CASE` arm into the next `CASE` or `DEFAULT`).
- `DEFAULT:` is optional, appears at most once as the final arm of `CHOOSE`, and does not require a trailing `BREAK;` (though `BREAK;` is allowed).

---

## 5. Grammar Transformations for Predictive Parsing

### 5.1 Left-Recursion Elimination

Immediate left recursion of the form:

$$A \to A\alpha_1 \mid A\alpha_2 \mid \beta$$

causes infinite recursion in a top-down recursive-descent parser. It is transformed into right recursion:

$$A \to \beta A', \qquad A' \to \alpha_1 A' \mid \alpha_2 A' \mid \varepsilon$$

#### Example 1: Additive Expressions (`<add_expr>`)

- **Before (left-recursive, not LL(1)):**

```bnf
<add_expr> ::= <add_expr> "+" <mul_expr>
             | <add_expr> "-" <mul_expr>
             | <mul_expr>
```

- **After (left-recursion eliminated):**

```bnf
<add_expr>      ::= <mul_expr> <add_expr_tail>
<add_expr_tail> ::= "+" <mul_expr> <add_expr_tail>
                  | "-" <mul_expr> <add_expr_tail>
                  | ε
```

The exact same transformation is applied to `<or_expr>`, `<and_expr>`, `<eq_expr>`, `<rel_expr>`, and `<mul_expr>`. In the recursive-descent parser, `<..._tail>` is implemented with a `while` loop so AST binary nodes remain **left-associative** (e.g., `(a - b) - c`).

### 5.2 Left Factoring

When multiple alternatives of a non-terminal share a common prefix $\alpha$:

$$A \to \alpha\beta_1 \mid \alpha\beta_2 \mid \gamma$$

a 1-token lookahead parser cannot choose between $\alpha\beta_1$ and $\alpha\beta_2$. Left factoring extracts the common prefix:

$$A \to \alpha A' \mid \gamma, \qquad A' \to \beta_1 \mid \beta_2$$

#### Example 1: Variable & Array Declarations (`<var_decl>`)

- **Before (4-way common prefix `INGREDIENT <type> IDENTIFIER`):**

```bnf
<var_decl> ::= INGREDIENT <type> IDENTIFIER ";"
             | INGREDIENT <type> IDENTIFIER "=" <expr> ";"
             | INGREDIENT <type> IDENTIFIER "[" WHOLE_LIT "]" ";"
             | INGREDIENT <type> IDENTIFIER "[" WHOLE_LIT "]" "=" "{" <expr_list> "}" ";"
```

- **After (left-factored):**

```bnf
<var_decl>        ::= INGREDIENT <type> IDENTIFIER <var_decl_tail> ";"
<var_decl_tail>   ::= "[" WHOLE_LIT "]" <array_init_opt>
                    | <scalar_init_opt>
<array_init_opt>  ::= "=" "{" <expr_list> "}" | ε
<scalar_init_opt> ::= "=" <expr> | ε
```

#### Example 2: Identifier Primaries (`<primary>`) and L-Values (`<lvalue>`)

- **Before (3-way common prefix `IDENTIFIER`):**

```bnf
<primary> ::= IDENTIFIER
            | IDENTIFIER "(" <arg_list_opt> ")"
            | IDENTIFIER "[" <expr> "]"
            | <literal>
            | "(" <expr> ")"
```

- **After (left-factored):**

```bnf
<primary>    ::= IDENTIFIER <id_postfix>
               | <literal>
               | "(" <expr> ")"
<id_postfix> ::= "(" <arg_list_opt> ")"
               | "[" <expr> "]"
               | ε
```

And similarly for `<lvalue>`:

- **Before:** `<lvalue> ::= IDENTIFIER | IDENTIFIER "[" <expr> "]"`
- **After:** `<lvalue> ::= IDENTIFIER <lvalue_tail>`, `<lvalue_tail> ::= "[" <expr> "]" | ε`

---

## 6. `FIRST` and `FOLLOW` Sets and LL(1) Analysis

Let:
- `T_TYPE` = `{ WHOLE, DECIMAL, LETTER, TEXT, BOOLEAN }`
- `T_STMT` = `{ INGREDIENT, SET, SERVE, TAKE, IF, CHOOSE, REPEAT, WHILE, DO, RETURN, BREAK, "{", IDENTIFIER }`
- `T_LIT` = `{ WHOLE_LIT, DECIMAL_LIT, LETTER_LIT, TEXT_LIT, TRUE, FALSE }`
- `T_EXPR` = `{ NOT, "-", "+", "(" , IDENTIFIER } ∪ T_LIT`
- `T_REL` = `{ "<", "<=", ">", ">=" }`
- `T_EQ` = `{ "==", "!=" }`
- `T_ADD` = `{ "+", "-" }`
- `T_MUL` = `{ "*", "/", "%" }`
- `T_EXPR_END` = `{ ";", ")", "]", ",", "}" }`

### 6.1 Complete `FIRST` and `FOLLOW` Table

| Non-Terminal | Nullable? | `FIRST` | `FOLLOW` |
| :--- | :---: | :--- | :--- |
| `<program>` | No | `{ METHOD, RECIPE }` | `{ $ }` (EOF) |
| `<method_decl_list>` | Yes | `{ METHOD, ε }` | `{ RECIPE, EOF }` |
| `<method_decl>` | No | `{ METHOD }` | `{ METHOD, RECIPE, EOF }` |
| `<main_recipe>` | No | `{ RECIPE }` | `{ METHOD, EOF }` |
| `<return_type>` | No | `{ VOID } ∪ T_TYPE` | `{ IDENTIFIER }` |
| `<type>` | No | `T_TYPE` | `{ IDENTIFIER }` |
| `<param_list_opt>` | Yes | `T_TYPE ∪ { ε }` | `{ ")" }` |
| `<param_list>` | No | `T_TYPE` | `{ ")" }` |
| `<param_list_tail>` | Yes | `{ ",", ε }` | `{ ")" }` |
| `<param>` | No | `T_TYPE` | `{ ",", ")" }` |
| `<block>` | No | `{ "{" }` | `T_STMT ∪ { "}", CASE, DEFAULT, OTHERWISE, WHILE, METHOD, RECIPE, EOF }` |
| `<stmt_list>` | Yes | `T_STMT ∪ { ε }` | `{ "}", CASE, DEFAULT }` |
| `<stmt>` | No | `T_STMT` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<var_decl>` | No | `{ INGREDIENT }` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<var_decl_tail>` | Yes | `{ "[", "=", ε }` | `{ ";" }` |
| `<array_init_opt>` | Yes | `{ "=", ε }` | `{ ";" }` |
| `<scalar_init_opt>` | Yes | `{ "=", ε }` | `{ ";" }` |
| `<assign_stmt>` | No | `{ SET }` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<lvalue>` | No | `{ IDENTIFIER }` | `{ "=", ")" }` |
| `<lvalue_tail>` | Yes | `{ "[", ε }` | `{ "=", ")" }` |
| `<serve_stmt>` | No | `{ SERVE }` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<take_stmt>` | No | `{ TAKE }` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<if_stmt>` | No | `{ IF }` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<else_opt>` | Yes | `{ OTHERWISE, ε }` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<else_body>` | No | `{ IF, "{" }` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<choose_stmt>` | No | `{ CHOOSE }` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<case_list>` | Yes | `{ CASE, ε }` | `{ DEFAULT, "}" }` |
| `<case_clause>` | No | `{ CASE }` | `{ CASE, DEFAULT, "}" }` |
| `<case_literal>` | No | `{ WHOLE_LIT, "-", LETTER_LIT, TRUE, FALSE }` | `{ ":" }` |
| `<default_opt>` | Yes | `{ DEFAULT, ε }` | `{ "}" }` |
| `<repeat_stmt>` | No | `{ REPEAT }` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<repeat_init>` | Yes | `{ INGREDIENT, SET, ε }` | `{ ";" }` |
| `<repeat_cond>` | Yes | `T_EXPR ∪ { ε }` | `{ ";" }` |
| `<repeat_update>` | Yes | `{ SET, ε }` | `{ ")" }` |
| `<while_stmt>` | No | `{ WHILE }` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<do_while_stmt>` | No | `{ DO }` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<return_stmt>` | No | `{ RETURN }` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<return_expr_opt>` | Yes | `T_EXPR ∪ { ε }` | `{ ";" }` |
| `<break_stmt>` | No | `{ BREAK }` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<call_stmt>` | No | `{ IDENTIFIER }` | `T_STMT ∪ { "}", CASE, DEFAULT }` |
| `<arg_list_opt>` | Yes | `T_EXPR ∪ { ε }` | `{ ")" }` |
| `<expr_list>` | No | `T_EXPR` | `{ ")", "}" }` |
| `<expr_list_tail>` | Yes | `{ ",", ε }` | `{ ")", "}" }` |
| `<expr>`, `<or_expr>` | No | `T_EXPR` | `T_EXPR_END` |
| `<or_expr_tail>` | Yes | `{ OR, ε }` | `T_EXPR_END` |
| `<and_expr>` | No | `T_EXPR` | `{ OR } ∪ T_EXPR_END` |
| `<and_expr_tail>` | Yes | `{ AND, ε }` | `{ OR } ∪ T_EXPR_END` |
| `<not_expr>` | No | `T_EXPR` | `{ AND, OR } ∪ T_EXPR_END` |
| `<eq_expr>` | No | `T_EXPR \ { NOT }` | `{ AND, OR } ∪ T_EXPR_END` |
| `<eq_expr_tail>` | Yes | `T_EQ ∪ { ε }` | `{ AND, OR } ∪ T_EXPR_END` |
| `<rel_expr>` | No | `T_EXPR \ { NOT }` | `T_EQ ∪ { AND, OR } ∪ T_EXPR_END` |
| `<rel_expr_tail>` | Yes | `T_REL ∪ { ε }` | `T_EQ ∪ { AND, OR } ∪ T_EXPR_END` |
| `<add_expr>` | No | `T_EXPR \ { NOT }` | `T_REL ∪ T_EQ ∪ { AND, OR } ∪ T_EXPR_END` |
| `<add_expr_tail>` | Yes | `T_ADD ∪ { ε }` | `T_REL ∪ T_EQ ∪ { AND, OR } ∪ T_EXPR_END` |
| `<mul_expr>` | No | `T_EXPR \ { NOT }` | `T_ADD ∪ T_REL ∪ T_EQ ∪ { AND, OR } ∪ T_EXPR_END` |
| `<mul_expr_tail>` | Yes | `T_MUL ∪ { ε }` | `T_ADD ∪ T_REL ∪ T_EQ ∪ { AND, OR } ∪ T_EXPR_END` |
| `<unary_expr>` | No | `T_EXPR \ { NOT }` | `T_MUL ∪ T_ADD ∪ T_REL ∪ T_EQ ∪ { AND, OR } ∪ T_EXPR_END` |
| `<primary>` | No | `{ IDENTIFIER, "(" } ∪ T_LIT` | `T_MUL ∪ T_ADD ∪ T_REL ∪ T_EQ ∪ { AND, OR } ∪ T_EXPR_END` |
| `<id_postfix>` | Yes | `{ "(", "[", ε }` | `T_MUL ∪ T_ADD ∪ T_REL ∪ T_EQ ∪ { AND, OR } ∪ T_EXPR_END` |

### 6.2 LL(1) Verification

A grammar is LL(1) iff for every non-terminal $A \to \alpha_1 \mid \alpha_2 \mid \dots \mid \alpha_k$:
1. $\text{FIRST}(\alpha_i) \cap \text{FIRST}(\alpha_j) = \emptyset$ for all $i \neq j$.
2. If $\alpha_i \Rightarrow^* \varepsilon$, then $\text{FIRST}(\alpha_j) \cap \text{FOLLOW}(A) = \emptyset$ for all $j \neq i$.

**Verification across CHAI's transformed CFG:**
- **Before transformation** (Section 5), the naive grammar is **NOT LL(1)** due to left recursion in expression rules and shared prefixes in `<var_decl>`, `<primary>`, and `<lvalue>`.
- **After transformation** (Section 3), every production in the CHAI CFG satisfies both LL(1) conditions:
  - All 13 `<stmt>` alternatives start with mutually disjoint tokens (`INGREDIENT`, `SET`, `SERVE`, `TAKE`, `IF`, `CHOOSE`, `REPEAT`, `WHILE`, `DO`, `RETURN`, `BREAK`, `{`, `IDENTIFIER`).
  - `<else_opt>` has `FIRST(OTHERWISE <else_body>) = { OTHERWISE }` and `FOLLOW(<else_opt>) = T_STMT ∪ { "}", CASE, DEFAULT }`, which does not contain `OTHERWISE` because `<if_stmt>` bodies always require `{ ... }`.
  - `<id_postfix>` has `FIRST = { "(", "[" }` and `FOLLOW` does not contain `"("` or `"["`, because calls/indexing only attach directly to `IDENTIFIER` in CHAI.
  - All `<..._tail>` and `<..._opt>` productions have `FIRST` tokens strictly disjoint from their `FOLLOW` sets.

**Important Distinction (Context-Free Syntax vs. Static Semantics):**
While the **context-free syntax** in Section 3 is strictly LL(1), the full CHAI language includes **context-sensitive static rules** that are intentionally *not* encoded in the CFG and are checked during semantic analysis (or a contextual identifier check):
- `RECIPE Main` requiring `IDENTIFIER.lexeme == "Main"`.
- No implicit fall-through (requiring `BREAK;` or `RETURN` at the end of every `CASE` arm).
- `BREAK;` allowed only inside loops or `CHOOSE`.
- Declaration-before-use, type compatibility, array bounds/initializer counts, and `RETURN` path coverage.

---

## 7. Chomsky Hierarchy Classification

The Chomsky hierarchy classifies formal grammars into four nested levels:

| Type | Grammar Class | Production Form ($\alpha \to \beta$) | Automaton | Role in CHAI |
| :---: | :--- | :--- | :--- | :--- |
| **Type 3** | **Regular** | $A \to aB$ or $A \to a$ (right-linear) | Finite Automaton (DFA / NFA) | **Lexical tokens** (keywords, identifiers, numbers, non-nested `/* ... */` comments, operators) |
| **Type 2** | **Context-Free** | $A \to \gamma$ ($A \in V_N, \gamma \in (V_N \cup V_T)^*$) | Pushdown Automaton (PDA) | **CHAI syntactic structure** (Section 3 BNF; specifically deterministic LL(1) CFL) |
| **Type 1** | **Context-Sensitive** | $\alpha A \beta \to \alpha \gamma \beta$ ($\|\gamma\| \ge 1$) | Linear-Bounded Automaton (LBA) | **Static semantic rules** (declare-before-use, type checking, arity matching, `BREAK` nesting) |
| **Type 0** | **Recursively Enumerable** | $\alpha \to \beta$ ($\alpha$ contains $\ge 1$ non-terminal) | Turing Machine | General computation / semantic equivalence & VM execution |

### Why Regular Expressions Alone Cannot Describe Nested Program Structure

Regular expressions (Type 3) correspond to **Deterministic Finite Automata (DFAs)**, which possess only a **finite number of states** $k$ and no auxiliary stack memory.

1. Consider nested blocks `{ { ... } }` or balanced parentheses `((...))` in CHAI expressions. This requires recognizing $\{ \texttt{(}^n \, \texttt{id} \, \texttt{)}^n \mid n \ge 0 \}$.
2. By the **Pumping Lemma for Regular Languages**, if a DFA with $k$ states recognizes $\texttt{(}^k \, \texttt{id} \, \texttt{)}^k$, it must visit some state twice while reading the first $k$ opening parentheses, creating a loop of length $p \ge 1$.
3. Repeating ("pumping") that loop produces $\texttt{(}^{k+p} \, \texttt{id} \, \texttt{)}^k$, which the DFA would accept even though its parentheses are unbalanced.
4. Therefore, arbitrarily nested expressions, nested `IF`/`WHILE` blocks, and recursive `METHOD` structures are **strictly beyond Type 3** and require a **Type 2 (Context-Free) grammar** and a stack (the call stack of CHAI's recursive-descent parser).

---

## 8. Requirement Checklist

Every mandatory requirement from the project rules and Phase 1 specification is covered in `docs/LANGUAGE_SPECIFICATION.md` and this document:

| Requirement | Grammar Production(s) | Spec Section | Status |
| :--- | :--- | :---: | :---: |
| Program structure & mandatory `RECIPE Main` | `<program>`, `<main_recipe>`, `<method_decl_list>` | §1 | Covered |
| Keywords & case-sensitive identifiers | Terminal alphabet, `IDENTIFIER` | §2 | Covered |
| Data types: `WHOLE`, `DECIMAL`, `LETTER`, `TEXT`, `BOOLEAN`, `VOID` | `<type>`, `<return_type>` | §3.1 | Covered |
| Numeric conversion (`WHOLE` → `DECIMAL` widening only) | Semantic rules | §3.2 | Covered |
| Literal formats & `//`, `/* ... */` comments | Lexical specification | §2.4, §2.5 | Covered |
| Arithmetic (`+ - * / %`), Relational (`> < >= <= == !=`), Logical (`AND OR NOT`) | `<or_expr>` … `<primary>` | §4 | Covered |
| Operator precedence & associativity | 9-level stratified expression grammar | §4 | Covered |
| Variable declaration, initialization, `SET` assignment | `<var_decl>`, `<assign_stmt>`, `<lvalue>` | §5.1, §5.3 | Covered |
| Arrays: declaration, initialization, indexing, assignment | `<var_decl_tail>`, `<id_postfix>`, `<lvalue_tail>` | §5.2, §5.3 | Covered |
| `TAKE` input & `SERVE` output | `<take_stmt>`, `<serve_stmt>` | §6 | Covered |
| `IF`, `OTHERWISE` (IF-ELSE), nested `IF`, dangling ELSE resolved | `<if_stmt>`, `<else_opt>`, `<else_body>` | §7.1 | Covered |
| `CHOOSE` / `CASE` / `DEFAULT` / `BREAK` (no fall-through) | `<choose_stmt>`, `<case_clause>`, `<default_opt>`, `<break_stmt>` | §7.2 | Covered |
| `REPEAT`, `WHILE`, `DO ... WHILE` loops | `<repeat_stmt>`, `<while_stmt>`, `<do_while_stmt>` | §8 | Covered |
| Functions (`METHOD`), parameters, calls, `RETURN` | `<method_decl>`, `<call_stmt>`, `<id_postfix>`, `<return_stmt>` | §9 | Covered |
| Scope & static semantic rules | Semantic specification | §10 | Covered |
| Complete formal BNF (no fragments) | Section 3 | — | Covered |
| `FIRST` and `FOLLOW` sets + LL(1) verification | Section 6 | — | Covered |
| Left-recursion elimination & left factoring examples | Section 5 | — | Covered |
| Chomsky hierarchy Types 0–3 & regex limitation proof | Section 7 | — | Covered |
| Mermaid compiler architecture diagram | Section 1 | — | Covered |
