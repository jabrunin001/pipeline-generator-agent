import yaml
from agent.contract import build_schema_yml

TARGET = {
    "model": "stg_trades",
    "description": "Cleaned trades.",
    "columns": [
        {"name": "trade_id", "type": "bigint", "nullable": False, "unique": True},
        {"name": "symbol", "type": "varchar", "nullable": False,
         "accepted_values": ["BTC-USD"]},
        {"name": "quantity_btc", "type": "double", "nullable": False},
    ],
}


def _tests_for(doc, col_name):
    cols = doc["models"][0]["columns"]
    entry = next(c for c in cols if c["name"] == col_name)
    return entry.get("data_tests", [])


def test_build_schema_yml_emits_contract_tests():
    doc = yaml.safe_load(build_schema_yml(TARGET))
    assert doc["version"] == 2
    assert doc["models"][0]["name"] == "stg_trades"

    trade_id = _tests_for(doc, "trade_id")
    assert "not_null" in trade_id
    assert "unique" in trade_id
    assert {"column_type": {"dtype": "bigint"}} in trade_id

    symbol = _tests_for(doc, "symbol")
    assert {"accepted_values": {"values": ["BTC-USD"]}} in symbol

    # nullable columns get no not_null; typed columns always get column_type
    qty = _tests_for(doc, "quantity_btc")
    assert "not_null" in qty
    assert {"column_type": {"dtype": "double"}} in qty
