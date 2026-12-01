"""CLI entry point for compiling and executing CHAI programs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from compiler.pipeline import compile_pipeline, execute_pipeline
from compiler.target import TargetProgram
from compiler.virtual_machine import VMResult


def compile_source(
    source: str, optimize: bool = True, num_registers: int = 6
) -> tuple[TargetProgram, str, str]:
    """Compile CHAI source via the shared pipeline, raising on any compiler error."""
    res = compile_pipeline(source, optimize=optimize, num_registers=num_registers)
    if not res.success or res.target is None or res.tac is None or res.final_tac is None:
        assert res.error is not None
        raise res.error
    return res.target, res.tac.format(), res.final_tac.format()


def run_source(
    source: str,
    optimize: bool = True,
    num_registers: int = 6,
    inputs: list[str] | None = None,
) -> VMResult:
    """Compile and execute CHAI source via the shared pipeline, raising on error."""
    res = execute_pipeline(
        source, optimize=optimize, num_registers=num_registers, inputs=inputs
    )
    if not res.success or res.vm_result is None:
        assert res.error is not None
        raise res.error
    return res.vm_result


def _run_direct_cli(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="chai",
        description="CHAI Compiler — Where Every Program Becomes a Recipe.",
    )
    parser.add_argument("file", type=Path, help="Path to .chai source file")
    parser.add_argument("--tokens", action="store_true", help="Display lexical tokens")
    parser.add_argument("--ast", action="store_true", help="Display Abstract Syntax Tree")
    parser.add_argument("--tac", action="store_true", help="Display unoptimized TAC")
    parser.add_argument("--optimized-tac", action="store_true", help="Display optimized TAC")
    parser.add_argument("--target", action="store_true", help="Display target VM instructions")
    parser.add_argument("--run", action="store_true", help="Execute compiled program in the VM")
    parser.add_argument("--no-optimize", action="store_true", help="Disable TAC optimizations")
    parser.add_argument(
        "--regs",
        type=int,
        default=6,
        help="Number of allocatable registers (1..6, default: 6)",
    )
    args = parser.parse_args(argv)

    if not args.file.exists():
        print(f"Error: file not found: {args.file}", file=sys.stderr)
        return 1

    source = args.file.read_text(encoding="utf-8")
    has_inspect_flag = any(
        [args.tokens, args.ast, args.tac, args.optimized_tac, args.target]
    )
    should_run = args.run or not has_inspect_flag

    if should_run:
        res = execute_pipeline(
            source,
            optimize=not args.no_optimize,
            num_registers=args.regs,
            output_consumer=print,
        )
    else:
        res = compile_pipeline(
            source, optimize=not args.no_optimize, num_registers=args.regs
        )

    if args.tokens and res.tokens is not None:
        print("=== TOKENS ===")
        for tok in res.tokens:
            print(f"  {tok}")

    if args.ast and res.ast_tree is not None:
        print("=== AST ===")
        print(res.ast_tree)

    if args.tac and res.tac is not None:
        print("=== TAC ===")
        print(res.tac.format())

    if args.optimized_tac and res.final_tac is not None:
        print("=== OPTIMIZED TAC ===")
        print(res.final_tac.format())

    if args.target and res.target is not None:
        print("=== TARGET ===")
        print(res.target.format())
        print(f"Estimated instruction cost: {res.target.estimated_cost}")

    if not res.success:
        print(f"Failed at {res.failed_phase} phase: {res.error}", file=sys.stderr)
        return 1
    return 0


def _run_subcommand_cli(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="chai",
        description="CHAI Compiler — Where Every Program Becomes a Recipe.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd in ("compile", "run"):
        p = sub.add_parser(cmd, help=f"{cmd.capitalize()} a .chai source file")
        p.add_argument("file", type=Path, help="Path to .chai source file")
        p.add_argument("--no-opt", "--no-optimize", dest="no_opt", action="store_true")
        p.add_argument("--regs", type=int, default=6)
        p.add_argument("--show-tac", action="store_true")
        p.add_argument("--show-target", action="store_true")

    args = parser.parse_args(argv)
    if not args.file.exists():
        print(f"Error: file not found: {args.file}", file=sys.stderr)
        return 1

    source = args.file.read_text(encoding="utf-8")
    if args.command == "run":
        res = execute_pipeline(
            source,
            optimize=not args.no_opt,
            num_registers=args.regs,
            output_consumer=print,
        )
    else:
        res = compile_pipeline(
            source, optimize=not args.no_opt, num_registers=args.regs
        )

    if args.show_tac and res.final_tac is not None:
        print("=== TAC ===")
        print(res.final_tac.format())
    if args.show_target and res.target is not None:
        print("=== TARGET ===")
        print(res.target.format())
        print(f"Estimated instruction cost: {res.target.estimated_cost}")

    if not res.success:
        print(str(res.error), file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    effective_argv = sys.argv[1:] if argv is None else argv
    if effective_argv and effective_argv[0] in ("compile", "run"):
        return _run_subcommand_cli(effective_argv)
    return _run_direct_cli(effective_argv)


if __name__ == "__main__":
    raise SystemExit(main())
