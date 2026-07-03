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
