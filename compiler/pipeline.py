"""Shared end-to-end CHAI compiler pipeline used by both the CLI and Streamlit GUI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from compiler.ast_nodes import Program, format_ast
from compiler.basic_blocks import FunctionBlocks, partition_program
from compiler.cfg import ControlFlowGraph, build_program_cfgs
from compiler.errors import ChaiError
from compiler.lexer import Lexer
from compiler.optimizer import ALL_PASSES, OptimizationManager, OptimizationReport
from compiler.parser import Parser
from compiler.semantic_analyzer import SemanticAnalyzer, SemanticResult
from compiler.tac import TACGenerator, TACProgram
from compiler.target import TargetGenerator, TargetProgram
from compiler.tokens import Token
from compiler.virtual_machine import VMResult, VirtualMachine

PIPELINE_PHASES: tuple[str, ...] = (
    "Lexical",
    "Syntax",
    "Semantic",
    "TAC",
    "Optimization",
    "Target",
    "VM",
)


@dataclass
class PipelineResult:
    """Structured result across all 7 compiler phases without fabricated outputs."""

    phase_status: dict[str, str] = field(
        default_factory=lambda: {phase: "pending" for phase in PIPELINE_PHASES}
    )
    failed_phase: str | None = None
    error: ChaiError | None = None
    syntax_errors: list[ChaiError] = field(default_factory=list)

    tokens: list[Token] | None = None
    ast: Program | None = None
    ast_tree: str | None = None
    semantic: SemanticResult | None = None
    tac: TACProgram | None = None
    basic_blocks: list[FunctionBlocks] | None = None
    cfgs: dict[str, ControlFlowGraph] | None = None
    optimization_report: OptimizationReport | None = None
    final_tac: TACProgram | None = None
    target: TargetProgram | None = None
    vm_result: VMResult | None = None

    @property
    def success(self) -> bool:
        return self.failed_phase is None


def _mark_remaining_skipped(status: dict[str, str], failed_phase: str) -> None:
    seen_failed = False
    for phase in PIPELINE_PHASES:
        if phase == failed_phase:
            status[phase] = "failed"
            seen_failed = True
        elif seen_failed:
            status[phase] = "skipped"


def compile_pipeline(
    source: str,
    optimize: bool = True,
    enabled_passes: list[str] | None = None,
    num_registers: int = 6,
) -> PipelineResult:
    """Run Phases 1-6/7 compilation (Lexer -> Parser -> Semantic -> TAC -> Opt -> Target)."""
    res = PipelineResult()

    # Phase 2: Lexical Analysis
    try:
        res.tokens = Lexer(source).tokenize()
        res.phase_status["Lexical"] = "passed"
    except ChaiError as err:
        res.failed_phase = "Lexical"
        res.error = err
        _mark_remaining_skipped(res.phase_status, "Lexical")
        return res

    # Phase 3: Syntax Analysis & AST
    parser = Parser(res.tokens)
    program, parse_errors = parser.parse_with_recovery()
    if parse_errors or program is None:
        res.failed_phase = "Syntax"
        res.error = parse_errors[0]
        res.syntax_errors = list(parse_errors)
        _mark_remaining_skipped(res.phase_status, "Syntax")
        return res
    res.ast = program
    res.ast_tree = format_ast(program)
    res.phase_status["Syntax"] = "passed"

    # Phase 4: Semantic Analysis & Symbol Table
    try:
        res.semantic = SemanticAnalyzer().analyze(res.ast)
        res.phase_status["Semantic"] = "passed"
    except ChaiError as err:
        res.failed_phase = "Semantic"
        res.error = err
        _mark_remaining_skipped(res.phase_status, "Semantic")
        return res

    # Phase 5: Three-Address Code (TAC)
    try:
        res.tac = TACGenerator().generate(res.ast, res.semantic)
        res.basic_blocks = partition_program(res.tac)
        res.cfgs = build_program_cfgs(res.tac)
        res.phase_status["TAC"] = "passed"
    except ChaiError as err:
        res.failed_phase = "TAC"
        res.error = err
        _mark_remaining_skipped(res.phase_status, "TAC")
        return res

    # Phase 6: Optimization
    if optimize:
        passes = list(ALL_PASSES) if enabled_passes is None else list(enabled_passes)
        mgr = OptimizationManager(enabled_passes=passes)
        res.optimization_report = mgr.optimize(res.tac)
        res.final_tac = res.optimization_report.optimized_tac
        res.basic_blocks = partition_program(res.final_tac)
        res.cfgs = res.optimization_report.cfgs
        res.phase_status["Optimization"] = "passed"
    else:
        res.final_tac = res.tac
        res.phase_status["Optimization"] = "skipped"

    # Phase 7a: Target Code Generation
    try:
        res.target = TargetGenerator(num_registers=num_registers).generate(res.final_tac)
        res.phase_status["Target"] = "passed"
    except ChaiError as err:
        res.failed_phase = "Target"
        res.error = err
        _mark_remaining_skipped(res.phase_status, "Target")
        return res

    return res


def execute_pipeline(
    source: str,
    optimize: bool = True,
    enabled_passes: list[str] | None = None,
    num_registers: int = 6,
    inputs: list[str] | None = None,
    output_consumer: Callable[[str], None] | None = None,
    record_trace: bool = False,
) -> PipelineResult:
    """Compile and execute a CHAI source program through the custom VM."""
    res = compile_pipeline(
        source,
        optimize=optimize,
        enabled_passes=enabled_passes,
        num_registers=num_registers,
    )
    if not res.success or res.target is None:
        return res

    try:
        vm = VirtualMachine(output_consumer=output_consumer)
        res.vm_result = vm.run(
            res.target, inputs=inputs, record_trace=record_trace
        )
        res.phase_status["VM"] = "passed"
    except ChaiError as err:
        res.failed_phase = "VM"
        res.error = err
        res.phase_status["VM"] = "failed"
    return res
