# Pipeline Generator Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A CLI that hands Claude a source schema + a target staging contract and runs a genuine tool-use loop — Claude writes a dbt model, runs `dbt run`/`dbt test` via tools, reads the failures, and retries until the contract's tests pass or an iteration cap is hit.

**Architecture:** A Python orchestrator (`agent/loop.py`) drives a manual Anthropic tool-use loop. Claude gets three tools — `write_model`, `run_dbt`, `run_tests` — implemented in `agent/tools.py` against a bundled dbt + DuckDB project. The target schema is the contract: `agent/contract.py` deterministically generates the `schema.yml` tests, so the agent must satisfy tests it did not author. The orchestrator owns guardrails only (iteration cap, sandboxed writes, tight error injection).

**Tech Stack:** Python 3.11, `anthropic` SDK, `dbt-core` + `dbt-duckdb` 1.10.x (1.11 is not yet on PyPI), `pyyaml`, `pytest`.

## Global Constraints

- Model ID is exactly `claude-sonnet-5` (verified against the claude-api skill).
- Anthropic call: `client.messages.create(...)`; omit the `thinking` param (adaptive is the default on Sonnet 5). Do **not** pass `budget_tokens`, `temperature`, `top_p`, or `top_k` — all 400 on Sonnet 5.
- The loop appends the assistant's full `response.content` (block objects, unmodified) back into `messages` every turn — never just the text.
- Parallel tool results go back in **one** user message per turn.
- `strict: true` lives on the tool definition (sibling of `name`/`input_schema`), not on `tool_choice`.
- The agent may write files only under `dbt_project/models/staging/`; dbt execution is confined to the bundled DuckDB.
- Tests run offline with no API key (mocked LLM); a live smoke test is gated behind `ANTHROPIC_API_KEY`.
- All dbt is invoked via subprocess with `cwd=dbt_project` and `DBT_PROFILES_DIR` set to the dbt project dir (dbt 1.10.x rejects `--profiles-dir` as a global flag): `dbt --no-use-colors <cmd> --select <model>`.

---

### Task 1: Repo scaffold + bundled dbt project + fixtures

**Files:**
- Create: `pyproject.toml`
- Create: `Makefile`
- Create: `agent/__init__.py`
- Create: `dbt_project/dbt_project.yml`
- Create: `dbt_project/profiles.yml`
- Create: `dbt_project/seeds/raw_trades.csv`
- Create: `dbt_project/macros/test_column_type.sql`
- Create: `dbt_project/models/staging/.gitkeep`
- Create: `schemas/trades/source.yml`
- Create: `schemas/trades/target.yml`

**Interfaces:**
- Produces: a dbt project with profile `pipeline_agent`, a seed `raw_trades` (all-string messy columns, one empty `qty_sats`), and a generic test `column_type(dtype=...)`. The `trades` case defines model `stg_trades` selecting from `{{ ref('raw_trades') }}`.

- [ ] **Step 1: Write `pyproject.toml`**

```toml
[project]
name = "pipeline-generator-agent"
version = "0.1.0"
description = "Agentic dbt pipeline generator: Claude writes a staging model, runs dbt run/test, and retries until the contract passes."
requires-python = ">=3.11"
dependencies = [
    "anthropic>=0.40",
    "dbt-core>=1.11,<1.12",
    "dbt-duckdb>=1.11,<1.12",
    "pyyaml>=6",
]

[project.optional-dependencies]
dev = ["pytest>=8"]

[project.scripts]
pipeline-agent = "cli:main"

[tool.setuptools]
py-modules = ["cli"]
packages = ["agent"]
```

- [ ] **Step 2: Write `Makefile`**

```make
.PHONY: install test demo clean

install:
	pip install -e ".[dev]"

test:
	pytest -q

demo:
	pipeline-agent generate trades

clean:
	rm -rf dbt_project/target dbt_project/logs dbt_project/*.duckdb dbt_project/models/staging/stg_trades.*
```

- [ ] **Step 3: Write `agent/__init__.py`** (empty file)

```python
```

- [ ] **Step 4: Write `dbt_project/dbt_project.yml`**

```yaml
name: pipeline_agent
version: "0.1.0"
config-version: 2
profile: pipeline_agent

model-paths: ["models"]
seed-paths: ["seeds"]
macro-paths: ["macros"]

models:
  pipeline_agent:
    staging:
      +materialized: table

seeds:
  pipeline_agent:
    raw_trades:
      +column_types:
        id: varchar
        sym: varchar
        qty_sats: varchar
        price_usd: varchar
        ts: varchar
        venue: varchar
```

- [ ] **Step 5: Write `dbt_project/profiles.yml`**

```yaml
pipeline_agent:
  target: dev
  outputs:
    dev:
      type: duckdb
      path: "pipeline_agent.duckdb"
      schema: main
      threads: 1
```

- [ ] **Step 6: Write `dbt_project/seeds/raw_trades.csv`** (note the empty `qty_sats` on T1003)

```csv
id,sym,qty_sats,price_usd,ts,venue
T1001,BTC-USD,150000000,64050.25,2026-06-01 14:32:05,coinbase
T1002,BTC-USD,25000000,63980.10,2026-06-01 15:01:22,coinbase
T1003,BTC-USD,,64110.00,2026-06-01 15:45:39,kraken
T1004,BTC-USD,300000000,64200.75,2026-06-02 09:12:00,coinbase
T1005,BTC-USD,5000000,63875.50,2026-06-02 10:03:11,kraken
```

- [ ] **Step 7: Write `dbt_project/macros/test_column_type.sql`** (generic test: fails rows whose runtime type doesn't match; nulls excluded so `not_null` owns null-checking)

```sql
{% test column_type(model, column_name, dtype) %}
select {{ column_name }} as value
from {{ model }}
where {{ column_name }} is not null
  and lower(typeof({{ column_name }})) not like lower('{{ dtype }}') || '%'
{% endtest %}
```

- [ ] **Step 8: Write `dbt_project/models/staging/.gitkeep`** (empty; keeps the dir the agent writes into)

```text
```

- [ ] **Step 9: Write `schemas/trades/source.yml`**

```yaml
seed: raw_trades
description: Raw BTC trade export from the exchange. All columns are strings; values are messy.
columns:
  - name: id
    type: varchar
    description: Trade identifier, prefixed with 'T' (e.g. 'T1001').
  - name: sym
    type: varchar
    description: Trading pair symbol.
  - name: qty_sats
    type: varchar
    description: Filled quantity in satoshis (1 BTC = 100,000,000 sats). May be empty.
  - name: price_usd
    type: varchar
    description: Fill price in USD.
  - name: ts
    type: varchar
    description: Execution timestamp, formatted 'YYYY-MM-DD HH:MM:SS'.
  - name: venue
    type: varchar
    description: Execution venue.
```

- [ ] **Step 10: Write `schemas/trades/target.yml`**

```yaml
model: stg_trades
source_seed: raw_trades
description: Cleaned, typed BTC trades staging table.
columns:
  - name: trade_id
    type: bigint
    nullable: false
    unique: true
  - name: symbol
    type: varchar
    nullable: false
    accepted_values: ["BTC-USD"]
  - name: quantity_btc
    type: double
    nullable: false
  - name: price_usd
    type: double
    nullable: false
  - name: executed_at
    type: timestamp
    nullable: false
  - name: venue
    type: varchar
    nullable: false
```

- [ ] **Step 11: Install and verify the substrate loads**

Run:
```bash
pip install -e ".[dev]"
cd dbt_project && dbt --no-use-colors --profiles-dir . seed && \
  python -c "import duckdb; print(duckdb.connect('pipeline_agent.duckdb').sql('select count(*) from raw_trades').fetchone())"
```
Expected: `dbt seed` completes without error and the DuckDB query prints `(5,)`.
(`import duckdb` works because `dbt-duckdb` pulls in the `duckdb` package.)

- [ ] **Step 12: Commit**

```bash
git add pyproject.toml Makefile agent/__init__.py dbt_project schemas
git commit -m "feat: scaffold repo, bundled dbt+DuckDB project, and trades fixtures"
```

---

### Task 2: Contract → schema.yml generator

**Files:**
- Create: `agent/contract.py`
- Test: `tests/test_contract.py`

**Interfaces:**
- Produces: `build_schema_yml(target: dict) -> str` (dbt `schema.yml` text with `data_tests`) and `load_yaml(path) -> dict`.
- Consumes: the `target.yml` shape from Task 1 (columns with `type`, `nullable`, optional `unique`, optional `accepted_values`).

- [ ] **Step 1: Write the failing test**

```python
# tests/test_contract.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_contract.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'agent.contract'`

- [ ] **Step 3: Write the implementation**

```python
# agent/contract.py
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_contract.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add agent/contract.py tests/test_contract.py
git commit -m "feat: generate dbt contract tests from target schema"
```

---

### Task 3: dbt tool implementations + output parsing

**Files:**
- Create: `agent/tools.py`
- Test: `tests/test_tools.py`

**Interfaces:**
- Consumes: nothing from earlier tasks (paths are module constants).
- Produces:
  - `ToolResult` dataclass: `ok: bool`, `content: str`.
  - `write_model(model_name: str, sql: str) -> ToolResult` (sandboxed to `models/staging/`).
  - `write_schema(model_name: str, schema_yml: str) -> None`.
  - `seed() -> ToolResult`, `run_dbt(model_name: str) -> ToolResult`, `run_tests(model_name: str) -> ToolResult`.
  - `_from_run_results() -> tuple[bool, str]` (parses `target/run_results.json`).
  - Module constants `DBT_DIR`, `STAGING_DIR`, `RUN_RESULTS`.

- [ ] **Step 1: Write the failing tests** (pure-unit: sandbox + run_results parsing, no dbt subprocess)

```python
# tests/test_tools.py
import json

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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_tools.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'agent.tools'`

- [ ] **Step 3: Write the implementation**

```python
# agent/tools.py
"""Tool implementations Claude drives: write the model, run dbt, run tests."""
from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

DBT_DIR = Path(__file__).resolve().parent.parent / "dbt_project"
STAGING_DIR = DBT_DIR / "models" / "staging"
RUN_RESULTS = DBT_DIR / "target" / "run_results.json"

_SAFE_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_OK_STATUSES = {"success", "pass"}
_MAX_CONTENT = 2000
_DBT_TIMEOUT = 300


@dataclass
class ToolResult:
    ok: bool
    content: str


def write_model(model_name: str, sql: str) -> ToolResult:
    if not _SAFE_NAME.match(model_name):
        return ToolResult(False, f"Invalid model name: {model_name!r}")
    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    path = (STAGING_DIR / f"{model_name}.sql").resolve()
    if STAGING_DIR.resolve() not in path.parents:
        return ToolResult(False, "Refusing to write outside the staging directory.")
    path.write_text(sql.strip() + "\n")
    return ToolResult(True, f"Wrote {path.name} ({len(sql)} chars).")


def write_schema(model_name: str, schema_yml: str) -> None:
    if not _SAFE_NAME.match(model_name):
        raise ValueError(f"Invalid model name: {model_name!r}")
    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    (STAGING_DIR / f"{model_name}.yml").write_text(schema_yml)


def seed() -> ToolResult:
    proc = _dbt(["seed"])
    return ToolResult(proc.returncode == 0, _clip(_tail(proc.stdout + "\n" + proc.stderr)))


def run_dbt(model_name: str) -> ToolResult:
    return _run_phase("run", model_name)


def run_tests(model_name: str) -> ToolResult:
    # The test phase is the contract oracle: zero selected tests must FAIL,
    # never silently pass.
    return _run_phase("test", model_name, require_results=True)


def _run_phase(phase: str, model_name: str, require_results: bool = False) -> ToolResult:
    RUN_RESULTS.unlink(missing_ok=True)
    proc = _dbt([phase, "--select", model_name])
    if RUN_RESULTS.exists():
        ok, summary = _from_run_results(require_results=require_results)
    else:  # dbt failed before writing results (e.g. a Jinja/parse error)
        ok = proc.returncode == 0
        summary = _tail(proc.stdout + "\n" + proc.stderr)
    label = "PASS" if ok else "FAIL"
    return ToolResult(ok, _clip(f"[dbt {phase}] {label}\n{summary}"))


def _from_run_results(require_results: bool = False) -> tuple[bool, str]:
    data = json.loads(RUN_RESULTS.read_text())
    results = data.get("results", [])
    if require_results and not results:
        return False, ("0 test nodes selected — expected contract tests for this "
                       "model (does the model exist and match the schema?)")
    problems = []
    for r in results:
        status = r.get("status")
        if status in _OK_STATUSES:
            continue
        msg = (r.get("message") or "").strip()
        fails = r.get("failures")
        if msg:
            detail = msg
        elif fails:
            detail = f"{fails} failing rows"
        else:
            detail = status
        problems.append(f"- {r.get('unique_id')}: {status}: {detail}")
    if problems:
        return False, "\n".join(problems)
    return True, "all nodes passed"


def _dbt(args: list[str]) -> subprocess.CompletedProcess:
    # dbt 1.10.x rejects --profiles-dir as a global flag; use the env var.
    # --no-partial-parse: the loop writes schema.yml (contract tests) before the
    # model file exists, and dbt's partial-parse cache would otherwise orphan
    # those tests across the separate seed/run/test subprocess invocations.
    env = {**os.environ, "DBT_PROFILES_DIR": str(DBT_DIR)}
    cmd = ["dbt", "--no-use-colors", "--no-partial-parse", *args]
    try:
        return subprocess.run(
            cmd, cwd=DBT_DIR, env=env,
            capture_output=True, text=True, timeout=_DBT_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            cmd, returncode=124, stdout="",
            stderr=f"dbt timed out after {_DBT_TIMEOUT}s: {' '.join(args)}",
        )


def _tail(text: str, n: int = 30) -> str:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return "\n".join(lines[-n:])


def _clip(s: str) -> str:
    return s if len(s) <= _MAX_CONTENT else s[:_MAX_CONTENT] + "\n…(truncated)"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_tools.py -q`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add agent/tools.py tests/test_tools.py
git commit -m "feat: dbt tool implementations with run_results parsing and sandboxed writes"
```

---

### Task 4: Prompt builders

**Files:**
- Create: `agent/prompts.py`
- Test: `tests/test_prompts.py`

**Interfaces:**
- Consumes: `source` / `target` dicts (from `contract.load_yaml`), the seed name, and the model name.
- Produces:
  - `SYSTEM: str` (constant).
  - `build_task_prompt(source: dict, target: dict, seed_name: str, model_name: str) -> str`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_prompts.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_prompts.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'agent.prompts'`

- [ ] **Step 3: Write the implementation**

```python
# agent/prompts.py
"""System and task prompt builders for the pipeline-generator agent."""
from __future__ import annotations

import yaml

SYSTEM = """You are a senior analytics engineer generating a dbt staging model.

You are given a raw source schema and a target staging contract. Write a single
dbt model (one SELECT) that transforms the source seed into the target contract,
then use the tools to run and test it. The contract's dbt tests are fixed and you
must make them pass: correct column types, no nulls in required columns, and only
the accepted values.

Rules:
- Use the tools to do the work; do not ask the user questions.
- Select from the seed with the ref shown in the task.
- Call write_model with the ENTIRE model each time (no diffs, no patches).
- After write_model, call run_dbt, then run_tests.
- When run_tests reports PASS you are done; stop calling tools.
- When a step FAILs, read the error, fix the SQL, and try again.
"""

_TASK_TEMPLATE = """## Source schema (a dbt seed named `{seed}`)

```yaml
{source_yaml}```

## Target contract (model `{model}`)

Produce exactly these columns, satisfying the generated dbt tests:

```yaml
{target_yaml}```

## Instructions

- The model file must be named `{model}` and select from `{{{{ ref('{seed}') }}}}`.
- Map source columns to target columns using the descriptions above.
- Values in the source are strings and may be messy — cast to the target types,
  convert units where the descriptions call for it, and exclude rows that would
  violate a not-null column.

Start by calling write_model.
"""


def build_task_prompt(source: dict, target: dict, seed_name: str, model_name: str) -> str:
    return _TASK_TEMPLATE.format(
        seed=seed_name,
        model=model_name,
        source_yaml=yaml.safe_dump(source, sort_keys=False),
        target_yaml=yaml.safe_dump(target, sort_keys=False),
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_prompts.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add agent/prompts.py tests/test_prompts.py
git commit -m "feat: system and task prompt builders"
```

---

### Task 5: LLM wrapper

**Files:**
- Create: `agent/llm.py`
- Test: `tests/test_llm.py`

**Interfaces:**
- Produces: `AnthropicLLM` with `create(**kwargs) -> Message` delegating to `client.messages.create`. Accepts an injected `client` for testing.

- [ ] **Step 1: Write the failing test** (verifies delegation without a network call)

```python
# tests/test_llm.py
from agent.llm import AnthropicLLM


class _FakeMessages:
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return "MESSAGE"


class _FakeClient:
    def __init__(self):
        self.messages = _FakeMessages()


def test_create_delegates_to_client():
    fake = _FakeClient()
    llm = AnthropicLLM(client=fake)
    out = llm.create(model="claude-sonnet-5", max_tokens=10, messages=[])
    assert out == "MESSAGE"
    assert fake.messages.calls[0]["model"] == "claude-sonnet-5"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_llm.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'agent.llm'`

- [ ] **Step 3: Write the implementation**

```python
# agent/llm.py
"""Thin wrapper over the Anthropic client so the loop can be tested with a fake."""
from __future__ import annotations

import anthropic


class AnthropicLLM:
    def __init__(self, client=None):
        self._client = client or anthropic.Anthropic()

    def create(self, **kwargs):
        return self._client.messages.create(**kwargs)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_llm.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add agent/llm.py tests/test_llm.py
git commit -m "feat: thin Anthropic LLM wrapper"
```

---

### Task 6: The agent loop

**Files:**
- Create: `agent/loop.py`
- Create: `tests/conftest.py`
- Test: `tests/test_loop.py`

**Interfaces:**
- Consumes: `contract.load_yaml`, `contract.build_schema_yml`, `tools.*`, `prompts.*`, and an LLM object exposing `create(**kwargs)` that returns an object with `.content` (list of blocks) and `.stop_reason`. Tool-use blocks expose `.type == "tool_use"`, `.name`, `.input` (dict), `.id`; text blocks expose `.type == "text"`, `.text`.
- Produces:
  - `Result` dataclass: `success: bool`, `attempts: int`, `trace: list[str]`, `final_sql: str | None`.
  - `run_agent(case_dir: Path, llm, max_iterations: int = 4, max_turns: int = 12) -> Result`.
  - `TOOLS: list[dict]` (Anthropic tool definitions), `MODEL: str = "claude-sonnet-5"`.

- [ ] **Step 1: Write `tests/conftest.py`** (fake LLM + block builders; the fixtures return real dbt-runnable SQL so the loop exercises the bundled project)

```python
# tests/conftest.py
from types import SimpleNamespace


def text_block(text):
    return SimpleNamespace(type="text", text=text)


def tool_block(name, input, id="tu_1"):
    return SimpleNamespace(type="tool_use", name=name, input=input, id=id)


def response(blocks, stop_reason="tool_use"):
    return SimpleNamespace(content=blocks, stop_reason=stop_reason)


class FakeLLM:
    """Returns scripted responses in order, ignoring the request contents."""

    def __init__(self, scripted):
        self._scripted = list(scripted)
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        if not self._scripted:
            # No more scripted turns: end cleanly with an empty text turn.
            return response([text_block("done")], stop_reason="end_turn")
        return self._scripted.pop(0)


GOOD_SQL = """
select
  cast(replace(id, 'T', '') as bigint)              as trade_id,
  sym                                                as symbol,
  cast(nullif(qty_sats, '') as double) / 100000000.0 as quantity_btc,
  cast(price_usd as double)                          as price_usd,
  cast(ts as timestamp)                              as executed_at,
  venue
from {{ ref('raw_trades') }}
where nullif(qty_sats, '') is not null
""".strip()

# executed_at left as a string -> column_type test fails.
BAD_SQL = """
select
  cast(replace(id, 'T', '') as bigint)              as trade_id,
  sym                                                as symbol,
  cast(nullif(qty_sats, '') as double) / 100000000.0 as quantity_btc,
  cast(price_usd as double)                          as price_usd,
  ts                                                 as executed_at,
  venue
from {{ ref('raw_trades') }}
where nullif(qty_sats, '') is not null
""".strip()
```

- [ ] **Step 2: Write the failing tests** (happy path, one-retry, exhausted — all run real dbt offline via the fake LLM)

```python
# tests/test_loop.py
from pathlib import Path

from agent.loop import run_agent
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
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `pytest tests/test_loop.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'agent.loop'`

- [ ] **Step 4: Write the implementation**

```python
# agent/loop.py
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
        if not sql:  # e.g. a turn truncated at max_tokens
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
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_loop.py -q`
Expected: PASS (3 passed). These invoke real `dbt seed`/`run`/`test` against the bundled DuckDB — no API key needed.

- [ ] **Step 6: Run the full suite**

Run: `pytest -q`
Expected: PASS (all tasks' tests green).

- [ ] **Step 7: Commit**

```bash
git add agent/loop.py tests/conftest.py tests/test_loop.py
git commit -m "feat: agent tool-use loop with contract-oracle retries and iteration cap"
```

---

### Task 7: CLI entrypoint + README

**Files:**
- Create: `cli.py`
- Create: `README.md`
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `agent.loop.run_agent`, `agent.llm.AnthropicLLM`.
- Produces: `main(argv=None) -> int`. Usage: `pipeline-agent generate trades [--max-iterations N]`. Prints the trace and a success/failure line; returns 0 on success, 1 on failure.

- [ ] **Step 1: Write the failing test** (drives `main` with an injected fake loop via monkeypatch — no dbt, no API)

```python
# tests/test_cli.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_cli.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'cli'`

- [ ] **Step 3: Write `cli.py`**

```python
# cli.py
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_cli.py -q`
Expected: PASS

- [ ] **Step 5: Write `README.md`**

```markdown
# Pipeline Generator Agent

Hand Claude a **source schema** and a **target staging contract**; it runs a
genuine tool-use loop — writing a dbt model, running `dbt run` / `dbt test`
through tools, reading the failures, and retrying until the contract's tests
pass or an iteration cap is hit. **The deliverable is the loop**, not the SQL.

## Why the tests are the oracle

The target schema *is* the contract. The agent does not write its own tests —
`agent/contract.py` deterministically generates the `schema.yml` tests
(`not_null`, `unique`, a custom `column_type` check, `accepted_values`) from the
target. The agent must produce SQL that satisfies tests it never saw the source
of, which is what makes `dbt test` a real pass/fail gate.

## Run it

```bash
make install
export ANTHROPIC_API_KEY=sk-ant-...
make demo            # pipeline-agent generate trades
```

The `trades` fixture is deliberately messy — string columns, a `T`-prefixed id,
quantities in satoshis, a string timestamp, and one empty quantity the contract
forbids — so first attempts can fail and the retry loop is visible. A
pass-on-first-try is possible; the loop is what's demonstrated.

## Test it (offline, no API key)

```bash
make test
```

The loop is exercised end-to-end with a mocked LLM (scripted SQL) against the
bundled dbt + DuckDB project: happy path, one-retry, and exhausted-retries.

## Layout

- `agent/loop.py` — the orchestrator (tool-use loop + guardrails).
- `agent/tools.py` — `write_model`, `run_dbt`, `run_tests` + `run_results.json` parsing.
- `agent/contract.py` — target schema → `schema.yml` contract tests.
- `dbt_project/` — bundled dbt + DuckDB project the agent writes into.
- `schemas/trades/` — the source + target contract for the demo case.

Model: `claude-sonnet-5`.
```

- [ ] **Step 6: Run the full suite and verify the offline story**

Run: `pytest -q`
Expected: PASS (all tests across all tasks).

- [ ] **Step 7: Commit**

```bash
git add cli.py README.md tests/test_cli.py
git commit -m "feat: CLI entrypoint and README"
```

---

### Task 8: Live smoke test (gated) + final verification

**Files:**
- Create: `tests/test_smoke_live.py`

**Interfaces:**
- Consumes: `agent.loop.run_agent`, `agent.llm.AnthropicLLM`. Skipped unless `ANTHROPIC_API_KEY` is set.

- [ ] **Step 1: Write the gated live test**

```python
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
```

- [ ] **Step 2: Verify it is skipped offline**

Run: `pytest tests/test_smoke_live.py -q`
Expected: `1 skipped` (no `ANTHROPIC_API_KEY`).

- [ ] **Step 3: Run the live loop once by hand** (requires a key)

Run:
```bash
export ANTHROPIC_API_KEY=sk-ant-...
pipeline-agent generate trades
```
Expected: the trace shows `write_model` → `run_dbt` → `run_tests`, possibly one or more retries, ending in `✅ SUCCESS` and the generated model SQL. If a key is unavailable, note that this manual step was skipped.

- [ ] **Step 4: Final full-suite verification (offline)**

Run: `pytest -q && make clean`
Expected: all tests pass; `make clean` removes `dbt_project/target`, `logs`, the `.duckdb` file, and the generated `stg_trades.*` so the repo is clean for a reviewer.

- [ ] **Step 5: Commit**

```bash
git add tests/test_smoke_live.py
git commit -m "test: gated live smoke test for the trades case"
```
```
