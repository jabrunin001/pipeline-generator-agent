# tests/test_smoke_live.py
import os
from pathlib import Path

import pytest

from agent.llm import AnthropicLLM
from agent.loop import run_agent

CASE = Path(__file__).resolve().parent.parent / "schemas" / "trades"


@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"),
                    reason="live test requires ANTHROPIC_API_KEY")
def test_live_generate_trades():
    result = run_agent(CASE, AnthropicLLM(), max_iterations=4)
    # The real model should satisfy the contract within the cap.
    assert result.success is True, "\n".join(result.trace)
    assert result.final_sql is not None
