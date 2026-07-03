import json

import pytest

from agent import tools


def test_write_model_rejects_unsafe_name():
    res = tools.write_model("../evil", "select 1")
    assert res.ok is False
    assert "Invalid model name" in res.content


def test_write_model_writes_into_staging(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "STAGING_DIR", tmp_path)
    res = tools.write_model("stg_trades", "select 1 as a")
    assert res.ok is True
    assert (tmp_path / "stg_trades.sql").read_text().strip() == "select 1 as a"


def test_from_run_results_flags_failures(tmp_path, monkeypatch):
    payload = {
        "results": [
            {"unique_id": "model.p.stg_trades", "status": "success"},
            {"unique_id": "test.p.column_type_stg_trades_executed_at",
             "status": "fail", "failures": 5, "message": None},
        ]
    }
    rr = tmp_path / "run_results.json"
    rr.write_text(json.dumps(payload))
    monkeypatch.setattr(tools, "RUN_RESULTS", rr)
    ok, summary = tools._from_run_results()
    assert ok is False
    assert "column_type_stg_trades_executed_at" in summary
    assert "5 failing rows" in summary


def test_from_run_results_all_pass(tmp_path, monkeypatch):
    payload = {"results": [
        {"unique_id": "model.p.stg_trades", "status": "success"},
        {"unique_id": "test.p.not_null_stg_trades_trade_id", "status": "pass"},
    ]}
    rr = tmp_path / "run_results.json"
    rr.write_text(json.dumps(payload))
    monkeypatch.setattr(tools, "RUN_RESULTS", rr)
    ok, summary = tools._from_run_results()
    assert ok is True
    assert summary == "all nodes passed"


def test_from_run_results_zero_test_nodes_is_failure(tmp_path, monkeypatch):
    rr = tmp_path / "run_results.json"
    rr.write_text(json.dumps({"results": []}))
    monkeypatch.setattr(tools, "RUN_RESULTS", rr)
    ok, summary = tools._from_run_results(require_results=True)
    assert ok is False
    assert "0 test nodes" in summary


def test_write_schema_rejects_unsafe_name():
    with pytest.raises(ValueError):
        tools.write_schema("../evil", "x")


def test_write_schema_writes_into_staging(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "STAGING_DIR", tmp_path)
    tools.write_schema("stg_trades", "version: 2\n")
    assert (tmp_path / "stg_trades.yml").read_text() == "version: 2\n"
