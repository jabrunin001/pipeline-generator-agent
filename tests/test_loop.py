from pathlib import Path

from agent.loop import run_agent, _dispatch
from tests.conftest import FakeLLM, GOOD_SQL, BAD_SQL, tool_block, response

CASE = Path(__file__).resolve().parent.parent / "schemas" / "trades"


def _write_run_test(sql, tid="tu"):
    return [
        response([tool_block("write_model", {"sql": sql}, id=f"{tid}_w")]),
        response([tool_block("run_dbt", {}, id=f"{tid}_r")]),
        response([tool_block("run_tests", {}, id=f"{tid}_t")]),
    ]


def test_happy_path_passes_first_try():
    llm = FakeLLM(_write_run_test(GOOD_SQL))
    result = run_agent(CASE, llm)
    assert result.success is True
    assert result.attempts == 1


def test_one_retry_then_passes():
    llm = FakeLLM(_write_run_test(BAD_SQL, "a") + _write_run_test(GOOD_SQL, "b"))
    result = run_agent(CASE, llm)
    assert result.success is True
    assert result.attempts == 2


def test_exhausts_iterations_and_fails():
    # Always-bad SQL: script more attempts than the cap allows.
    script = []
    for i in range(6):
        script += _write_run_test(BAD_SQL, f"c{i}")
    llm = FakeLLM(script)
    result = run_agent(CASE, llm, max_iterations=2)
    assert result.success is False
    assert result.attempts == 2
    assert result.final_sql is not None


def test_dispatch_write_model_missing_sql_is_error():
    out = _dispatch(tool_block("write_model", {}), "stg_trades")
    assert out.ok is False
    assert "sql" in out.content.lower()
