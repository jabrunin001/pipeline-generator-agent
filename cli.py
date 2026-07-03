"""CLI entrypoint: `pipeline-agent generate <case>`."""
from __future__ import annotations

import argparse
from pathlib import Path

from agent.llm import AnthropicLLM
from agent.loop import run_agent

SCHEMAS = Path(__file__).resolve().parent / "schemas"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="pipeline-agent")
    parser.add_argument("command", choices=["generate"])
    parser.add_argument("case", help="a case directory under schemas/ (e.g. trades)")
    parser.add_argument("--max-iterations", type=int, default=4)
    args = parser.parse_args(argv)

    case_dir = SCHEMAS / args.case
    if not case_dir.is_dir():
        parser.error(f"unknown case: {args.case!r} (looked in {SCHEMAS})")

    result = run_agent(case_dir, AnthropicLLM(), max_iterations=args.max_iterations)

    print("\n".join(result.trace))
    print("\n" + ("✅ SUCCESS" if result.success else "❌ FAILED"))
    if result.success and result.final_sql:
        print("\n--- generated model ---\n" + result.final_sql)
    return 0 if result.success else 1
