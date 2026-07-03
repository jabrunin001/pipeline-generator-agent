"""Orchestrator: the genuine tool-use loop with guardrails."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import prompts, tools
from .contract import build_schema_yml, load_yaml

MODEL = "claude-sonnet-5"
MAX_TOKENS = 8000

TOOLS = [
    {
        "name": "write_model",
        "description": "Write the complete dbt model SQL to the staging directory. "
                       "Always send the entire model, not a diff.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sql": {"type": "string",
                        "description": "The complete dbt model SQL (a single SELECT)."}
            },
            "required": ["sql"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "run_dbt",
        "description": "Run `dbt run` to build the model against the seeded DuckDB.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "run_tests",
        "description": "Run `dbt test` to check the model against the contract.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]


@dataclass
class Result:
    success: bool
    attempts: int
    trace: list[str]
    final_sql: str | None


def run_agent(case_dir: Path, llm, max_iterations: int = 4, max_turns: int = 12) -> Result:
    source = load_yaml(case_dir / "source.yml")
    target = load_yaml(case_dir / "target.yml")
    model_name = target["model"]
    seed_name = target["source_seed"]

    trace: list[str] = []
    final_sql: str | None = None
    attempts = 0

    # Guardrail setup: contract tests are ours, not the agent's.
    tools.write_schema(model_name, build_schema_yml(target))
    seed_res = tools.seed()
    trace.append(f"seed: {'ok' if seed_res.ok else 'FAIL'}")
    if not seed_res.ok:
        trace.append(seed_res.content)
        return Result(False, 0, trace, None)

    system = prompts.SYSTEM
    user = prompts.build_task_prompt(source, target, seed_name, model_name)
    messages: list[dict] = [{"role": "user", "content": user}]

    for _ in range(max_turns):
        resp = llm.create(model=MODEL, max_tokens=MAX_TOKENS, system=system,
                          tools=TOOLS, messages=messages)

        if getattr(resp, "stop_reason", None) == "refusal":
            trace.append("claude: refused")
            return Result(False, attempts, trace, final_sql)

        if getattr(resp, "stop_reason", None) == "max_tokens":
            trace.append("claude: (response truncated at max_tokens)")

        # Preserve full content (incl. thinking blocks) for the next turn.
        messages.append({"role": "assistant", "content": resp.content})

        for block in resp.content:
            if getattr(block, "type", None) == "text" and block.text.strip():
                trace.append(f"claude: {block.text.strip()[:200]}")

        tool_uses = [b for b in resp.content if getattr(b, "type", None) == "tool_use"]
        if not tool_uses:
            trace.append("claude: (no tool call — ending)")
            break

        result_blocks = []
        for tu in tool_uses:
            out = _dispatch(tu, model_name)
            first_line = out.content.splitlines()[0] if out.content else ""
            trace.append(f"tool {tu.name}: {'ok' if out.ok else 'FAIL'} — {first_line}")

            if tu.name == "write_model":
                final_sql = tu.input.get("sql", final_sql)

            if tu.name == "run_tests":
                attempts += 1
                if out.ok:
                    trace.append(f"SUCCESS after {attempts} test attempt(s)")
                    result_blocks.append(_tool_result(tu.id, out.content))
                    messages.append({"role": "user", "content": result_blocks})
                    return Result(True, attempts, trace, final_sql)
                if attempts >= max_iterations:
                    trace.append(f"exhausted {max_iterations} attempt(s)")
                    result_blocks.append(_tool_result(tu.id, out.content, is_error=True))
                    messages.append({"role": "user", "content": result_blocks})
                    return Result(False, attempts, trace, final_sql)

            result_blocks.append(_tool_result(tu.id, out.content, is_error=not out.ok))

        messages.append({"role": "user", "content": result_blocks})

    return Result(False, attempts, trace, final_sql)


def _dispatch(tu, model_name: str) -> tools.ToolResult:
    if tu.name == "write_model":
        sql = tu.input.get("sql")
        if not sql:
            return tools.ToolResult(False, "write_model requires a non-empty 'sql'.")
        return tools.write_model(model_name, sql)
    if tu.name == "run_dbt":
        return tools.run_dbt(model_name)
    if tu.name == "run_tests":
        return tools.run_tests(model_name)
    return tools.ToolResult(False, f"unknown tool: {tu.name}")


def _tool_result(tool_use_id: str, content: str, is_error: bool = False) -> dict:
    return {
        "type": "tool_result",
        "tool_use_id": tool_use_id,
        "content": content,
        "is_error": is_error,
    }
