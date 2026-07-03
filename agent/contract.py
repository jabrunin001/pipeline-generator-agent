"""Derive dbt schema.yml tests deterministically from a target-schema contract."""
from __future__ import annotations

from pathlib import Path

import yaml


def build_schema_yml(target: dict) -> str:
    """Render a dbt schema.yml (as text) whose tests encode the target contract."""
    columns = []
    for col in target["columns"]:
        tests: list = []
        if not col.get("nullable", True):
            tests.append("not_null")
        if col.get("unique"):
            tests.append("unique")
        if "type" in col:
            tests.append({"column_type": {"dtype": col["type"]}})
        if "accepted_values" in col:
            tests.append({"accepted_values": {"values": col["accepted_values"]}})
        entry: dict = {"name": col["name"]}
        if tests:
            entry["data_tests"] = tests
        columns.append(entry)

    doc = {
        "version": 2,
        "models": [
            {
                "name": target["model"],
                "description": target.get("description", ""),
                "columns": columns,
            }
        ],
    }
    return yaml.safe_dump(doc, sort_keys=False)


def load_yaml(path: str | Path) -> dict:
    return yaml.safe_load(Path(path).read_text())
