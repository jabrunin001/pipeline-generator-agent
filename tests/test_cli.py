import cli
from agent.loop import Result


def test_main_generate_success(monkeypatch, capsys):
    def fake_run_agent(case_dir, llm, max_iterations=4):
        return Result(True, 1, ["seed: ok", "SUCCESS after 1 test attempt(s)"], "select 1")

    monkeypatch.setattr(cli, "run_agent", fake_run_agent)
    monkeypatch.setattr(cli, "AnthropicLLM", lambda: object())
    rc = cli.main(["generate", "trades"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "SUCCESS" in out


def test_main_unknown_case_errors(monkeypatch):
    try:
        cli.main(["generate", "does-not-exist"])
    except SystemExit as e:
        assert e.code != 0
    else:
        raise AssertionError("expected SystemExit for unknown case")
