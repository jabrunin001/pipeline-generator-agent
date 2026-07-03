from agent import prompts


def test_task_prompt_embeds_schemas_and_seed_ref():
    source = {"columns": [{"name": "id", "type": "varchar"}]}
    target = {"model": "stg_trades",
              "columns": [{"name": "trade_id", "type": "bigint"}]}
    out = prompts.build_task_prompt(source, target, "raw_trades", "stg_trades")
    assert "raw_trades" in out
    assert "{{ ref('raw_trades') }}" in out
    assert "stg_trades" in out
    assert "trade_id" in out
    assert "id" in out


def test_system_prompt_forbids_questions_and_diffs():
    assert "do not ask" in prompts.SYSTEM.lower()
    assert "write_model" in prompts.SYSTEM
