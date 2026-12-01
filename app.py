"""Streamlit mini-IDE for the CHAI Compiler."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from compiler.basic_blocks import format_basic_blocks
from compiler.optimizer import ALL_PASSES
from compiler.pipeline import PIPELINE_PHASES, PipelineResult, compile_pipeline, execute_pipeline

EXAMPLES_DIR = Path(__file__).parent / "examples"

DEFAULT_CODE = """// Welcome to CHAI — Where Every Program Becomes a Recipe.
RECIPE Main {
    INGREDIENT TEXT drink = "Masala Chai";
    INGREDIENT WHOLE cups = 2;
    SERVE("Brewing ", cups, " cups of ", drink, "!");
}
"""


def _load_example_files() -> dict[str, Path]:
    if not EXAMPLES_DIR.exists():
        return {}
    return {p.name: p for p in sorted(EXAMPLES_DIR.glob("*.chai"))}


def _apply_theme() -> None:
    st.markdown(
        """
        <style>
        .stApp {
            background-color: #FAF5EB;
            color: #3B2314;
        }
        section[data-testid="stSidebar"] {
            background-color: #EFE6D5;
            border-right: 1px solid #D8C7AE;
        }
        h1, h2, h3 {
            color: #5C3A21;
        }
        .chai-banner {
            background: linear-gradient(90deg, #EFE6D5 0%, #F7EFE1 100%);
            border-left: 5px solid #D97736;
            padding: 0.75rem 1rem;
            border-radius: 6px;
            margin-bottom: 0.75rem;
        }
        .phase-pill {
            padding: 0.4rem 0.5rem;
            border-radius: 6px;
            text-align: center;
            font-weight: 600;
            font-size: 0.85rem;
            border: 1px solid #D8C7AE;
        }
        .phase-passed { background-color: #E3F0DF; color: #24571B; border-color: #9BC48F; }
        .phase-failed { background-color: #F9E0DC; color: #8A1F11; border-color: #D9867A; }
        .phase-skipped { background-color: #EFE6D5; color: #7C6A58; }
        .phase-pending { background-color: #FAF5EB; color: #8C7A68; }
        textarea {
            font-family: 'Consolas', 'Courier New', monospace !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_pipeline_status(result: PipelineResult | None) -> None:
    st.markdown("**7-Phase Compiler Pipeline**")
    cols = st.columns(len(PIPELINE_PHASES))
    for col, phase in zip(cols, PIPELINE_PHASES):
        status = result.phase_status[phase] if result is not None else "pending"
        icon = {"passed": "PASS", "failed": "FAIL", "skipped": "SKIP", "pending": "WAIT"}.get(
            status, "WAIT"
        )
        col.markdown(
            f'<div class="phase-pill phase-{status}">{phase}<br/><small>{icon}</small></div>',
            unsafe_allow_html=True,
        )


def main() -> None:
    st.set_page_config(
        page_title="CHAI Compiler IDE",
        page_icon="🍵",
        layout="wide",
    )
    _apply_theme()

    if "chai_code" not in st.session_state:
        st.session_state.chai_code = DEFAULT_CODE
    if "take_inputs" not in st.session_state:
        st.session_state.take_inputs = ""
    if "pipeline_result" not in st.session_state:
        st.session_state.pipeline_result = None

    st.markdown(
        '<div class="chai-banner">'
        '<h2 style="margin:0;">CHAI Compiler Mini-IDE</h2>'
        '<span style="color:#7A5230;">Cooking and Algorithmic Instruction Language — '
        '<em>"Where Every Program Becomes a Recipe."</em></span>'
        "</div>",
        unsafe_allow_html=True,
    )

    examples = _load_example_files()

    with st.sidebar:
        st.subheader("Examples")
        if examples:
            selected_ex = st.selectbox("Choose example", list(examples.keys()))
            if st.button("Load Example", use_container_width=True):
                st.session_state.chai_code = examples[selected_ex].read_text(encoding="utf-8")
                st.session_state.pipeline_result = None
                st.rerun()

        st.divider()
        st.subheader("Optimization Passes")
        enable_opt = st.checkbox("Enable Optimization", value=True)
        enabled_passes: list[str] = []
        for pname in ALL_PASSES:
            if st.checkbox(pname, value=True, disabled=not enable_opt, key=f"opt_{pname}"):
                enabled_passes.append(pname)

        st.divider()
        num_regs = st.slider("Allocatable Registers (Linear Scan)", min_value=1, max_value=6, value=6)

    # Editor & Input
    col_editor, col_input = st.columns([3, 1])
    with col_editor:
        code = st.text_area(
            "CHAI Source Code Editor (plain monospace editor)",
            key="chai_code",
            height=300,
        )
    with col_input:
        take_raw = st.text_area(
            "TAKE() Input Lines (one per line)",
            key="take_inputs",
            height=300,
            placeholder="Example:\n20\nZonia\nTRUE",
        )

    # Action Buttons
    b1, b2, b3, b4, b5 = st.columns(5)
    clicked_compile = b1.button("Compile", use_container_width=True)
    clicked_run = b2.button("Run", use_container_width=True)
    clicked_both = b3.button("Compile & Run", type="primary", use_container_width=True)
    if b4.button("Clear", use_container_width=True):
        st.session_state.chai_code = ""
        st.session_state.pipeline_result = None
        st.rerun()
    if b5.button("Reset", use_container_width=True):
        st.session_state.chai_code = DEFAULT_CODE
        st.session_state.take_inputs = ""
        st.session_state.pipeline_result = None
        st.rerun()

    input_lines = take_raw.splitlines() if take_raw else []

    if clicked_compile:
        st.session_state.pipeline_result = compile_pipeline(
            code,
            optimize=enable_opt,
            enabled_passes=enabled_passes,
            num_registers=num_regs,
        )
    elif clicked_run or clicked_both:
        st.session_state.pipeline_result = execute_pipeline(
            code,
            optimize=enable_opt,
            enabled_passes=enabled_passes,
            num_registers=num_regs,
            inputs=input_lines,
            record_trace=True,
        )

    res: PipelineResult | None = st.session_state.pipeline_result
    _render_pipeline_status(res)
    st.write("")

    tabs = st.tabs(
        [
            "Output",
            "Tokens",
            "AST",
            "Symbol Table & Semantics",
            "TAC",
            "Basic Blocks",
            "CFG",
            "Optimized TAC",
            "Target Code",
            "Execution Trace",
            "Errors",
        ]
    )

    with tabs[0]:
        if res is None:
            st.info("Click Compile or Compile & Run to see program output.")
        elif res.vm_result is not None:
            st.code(res.vm_result.output or "(no output produced)", language="text")
            st.caption(
                f"VM halted={res.vm_result.halted} | Steps executed: {res.vm_result.steps_executed}"
            )
        elif res.failed_phase is not None:
            st.error(f"Stopped at {res.failed_phase} phase: {res.error}")
        else:
            st.info("Compilation succeeded. Click Run or Compile & Run to execute in the VM.")

    with tabs[1]:
        if res and res.tokens is not None:
            rows = [
                {
                    "Index": idx,
                    "Type": t.token_type.name,
                    "Lexeme": t.lexeme,
                    "Line": t.line,
                    "Column": t.column,
                }
                for idx, t in enumerate(res.tokens)
            ]
            st.dataframe(rows, use_container_width=True, hide_index=True)
        else:
            st.info("No tokens available.")

    with tabs[2]:
        if res and res.ast_tree is not None:
            st.code(res.ast_tree, language="text")
        else:
            st.info("No AST available.")

    with tabs[3]:
        if res and res.semantic is not None:
            st.code(res.semantic.symbol_table.format_table(), language="text")
        else:
            st.info("No semantic analysis results available.")

    with tabs[4]:
        if res and res.tac is not None:
            st.code(res.tac.format(), language="text")
            st.caption(f"Unoptimized TAC instructions: {len(res.tac.instructions)}")
        else:
            st.info("No TAC generated.")

    with tabs[5]:
        if res and res.basic_blocks is not None:
            st.code(format_basic_blocks(res.basic_blocks), language="text")
        else:
            st.info("No basic blocks available.")

    with tabs[6]:
        if res and res.cfgs:
            for fname, cfg in res.cfgs.items():
                st.markdown(f"**{fname}**")
                st.code(cfg.format_cfg(), language="text")
                with st.expander(f"Mermaid CFG ({fname})"):
                    st.code(cfg.to_mermaid(), language="mermaid")
        else:
            st.info("No CFG available.")

    with tabs[7]:
        if res and res.optimization_report is not None:
            st.code(res.optimization_report.optimized_tac.format(), language="text")
            st.code(res.optimization_report.format_summary(), language="text")
        elif res and res.final_tac is not None:
            st.info("Optimization is disabled; showing unoptimized TAC.")
            st.code(res.final_tac.format(), language="text")
        else:
            st.info("No optimized TAC available.")

    with tabs[8]:
        if res and res.target is not None:
            st.code(res.target.format(), language="text")
            st.caption(
                f"Target instructions: {len(res.target.instructions)} | "
                f"Estimated cost: {res.target.estimated_cost}"
            )
            for fname, alloc in res.target.allocations.items():
                with st.expander(f"Register Allocation ({fname})"):
                    st.write("Registers:", alloc.reg_map)
                    st.write("Spilled to memory:", alloc.spill_map)
        else:
            st.info("No target instructions generated.")

    with tabs[9]:
        if res and res.vm_result is not None and res.vm_result.trace:
            trace_rows = [
                {
                    "Step": e.step,
                    "PC": e.pc,
                    "Function": e.function_name,
                    "Instruction": e.instruction,
                }
                for e in res.vm_result.trace
            ]
            st.dataframe(trace_rows, use_container_width=True, hide_index=True)
        else:
            st.info("Run the program to inspect VM execution trace.")

    with tabs[10]:
        if res and res.error is not None:
            st.error(f"Failed phase: {res.failed_phase}")
            if res.syntax_errors:
                for err in res.syntax_errors:
                    st.code(str(err), language="text")
            else:
                st.code(str(res.error), language="text")
        elif res is not None:
            st.success("No errors detected.")
        else:
            st.info("No errors.")


if __name__ == "__main__":
    main()
