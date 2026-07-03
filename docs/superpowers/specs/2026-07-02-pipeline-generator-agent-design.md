# Pipeline Generator Agent — Design

**Date:** 2026-07-02
**Status:** Approved (brainstorming), pending implementation plan

## Summary

A command-line agent that, given a **source schema** and a **target staging
contract**, runs a genuine LLM tool-use loop in which Claude writes a dbt model,
executes `dbt run` / `dbt test` through tools, reads the failures, and retries
until the contract's tests pass or an iteration cap is hit.

The deliverable is **the agent loop** — tool calls, a validation step, error
handling when generated code fails, and retry logic — not the generated SQL.
This is the Coinbase Sr Analytics Engineer job description in miniature:
agentic system design, dbt fluency, and LLM tool use in a real data context.

## Goals

- Demonstrate a genuine agentic loop: Claude decides when to write, run, and fix.
- Prove correctness against a real oracle (`dbt test` derived from a contract).
- Be fully reproducible: one `git clone`, one command, it runs.
- Testable offline (mocked LLM) so CI is deterministic and free.

## Non-goals

- Not a production pipeline service (no FastAPI, no server surface — CLI only).
- Not join-heavy reconciliation model generation (source→staging normalize only;
  reconciliation is a possible future stretch case).
- Not a general dbt project — the bundled dbt project exists only as the agent's target.

## Decisions (from brainstorming)

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Placement | New standalone repo, bundling a minimal dbt+DuckDB project | Separate portfolio showcase; one clone runs it; no coupling to crypto-recon-mart |
| Task scope | Source → staging normalize (rename, cast, map columns) | Realistic, reliably demoable, meaningful tests |
| Interface | CLI script | Fastest to build; the loop is the deliverable; easy for a reviewer to run |
| Loop style | Genuine tool-use loop with orchestrator guardrails | The actual JD flex; guardrails give it deterministic reliability |
| Tests | Contract oracle — tests derived deterministically from the target schema | Tests the agent didn't author are a real pass/fail gate; self-authored tests prove nothing |
| Model | `claude-sonnet-5` (confirm params vs claude-api skill at impl time) | Fast/cheap/capable for codegen |

## Repo layout

```
pipeline-generator-agent/
  agent/
    loop.py        # orchestrator: the agent loop + iteration cap + guardrails
    tools.py       # write_model, run_dbt, run_tests (tool implementations)
    contract.py    # derive schema.yml tests from the target schema
    prompts.py     # system + task prompt builders
    llm.py         # Anthropic client wrapper
  schemas/trades/
    source.yml     # messy raw exchange export schema
    target.yml     # clean staging contract (columns, types, constraints)
  dbt_project/     # bundled minimal dbt + DuckDB project
    dbt_project.yml
    profiles.yml
    models/staging/       # agent writes here (only)
    seeds/raw_trades.csv  # real rows so run/test have data to operate on
  cli.py           # `pipeline-agent generate trades`
  tests/           # pytest, mocked LLM — runs offline
  README.md
  pyproject.toml
  Makefile
```

Conventions mirror crypto-recon-mart (staging views, `schema.yml` tests).

## Architecture

### The agent loop (chosen: genuine tool-use)

Claude is given three tools and drives itself:

- `write_model(sql: str)` — write the candidate dbt model into `models/staging/`.
- `run_dbt()` — run `dbt run --select <model>` against the seeded DuckDB.
- `run_tests()` — run `dbt test --select <model>`.

The orchestrator (`loop.py`) owns **only the guardrails**, not the reasoning:

- Max iterations (default 4). On exhaustion → return failure with the full trace.
- Sandboxing: writes restricted to `models/staging/`; execution confined to the
  bundled DuckDB.
- Structured error injection: parse `target/run_results.json` for precise
  compile/test failures and feed back a tight message (not a raw log dump).

Rejected alternative — orchestrator-driven loop where Claude only emits SQL text
and the harness owns control flow: more deterministic but it is a codegen-retry
script, not an agent. Weaker showcase.

### Tests as a contract oracle

The **target schema IS the contract.** `contract.py` deterministically generates
`schema.yml` tests from it (`not_null` on required columns, type / accepted-values
checks). The agent must generate SQL that satisfies tests it did not author,
which is what makes `dbt test` a meaningful gate. The agent may optionally draft
additional tests as a secondary output, but the contract tests are ground truth.

### Data flow

```
source.yml + target.yml
  → build prompt (prompts.py)
  → Claude calls write_model  → orchestrator writes SQL to models/staging/
  → Claude calls run_dbt      → materializes model against seeded DuckDB
  → Claude calls run_tests    → dbt test against contract-derived schema.yml
  → orchestrator parses run_results.json → injects tight error feedback
  → Claude revises
  → repeat until all tests pass OR iteration cap → print full trace
```

## Error handling

- **dbt subprocess:** capture returncode / stdout / stderr with a timeout; parse
  `target/run_results.json` for structured failures.
- **Loop:** hard iteration cap; on exhaustion return failure with the full trace.
- **Sandbox:** writes restricted to `models/staging/`; execution confined to the
  bundled DuckDB file.
- **LLM API:** retry transient API errors with backoff.

## Honest demo (retries actually fire)

The `trades` fixture is deliberately messy so first attempts plausibly fail and
the retry loop is visible rather than theater:

- a string timestamp column requiring an explicit cast,
- a units column requiring conversion (satoshis → BTC),
- a nullable source field the target contract forbids (must be coalesced/filtered).

The README notes that a pass-on-first-try is possible; the loop is what is
demonstrated, not a guaranteed failure.

## Testing

- **pytest with a mocked LLM** (recorded responses) — deterministic, offline, free in CI:
  - happy path (valid model first try),
  - one-retry path (bad first response → corrected second),
  - exhausted-retries path (cap reached → failure with trace).
- **Live smoke test** gated behind `ANTHROPIC_API_KEY`.
- `make test` runs offline; `make demo` runs the live loop.

## Success criteria

- `pipeline-agent generate trades` produces a passing staging model in the
  bundled dbt project and prints the full trace (tool calls, dbt output, retries).
- A reviewer can `git clone && make demo` with an `ANTHROPIC_API_KEY` and watch it work.
- `make test` passes offline with no API key.

## Future stretch (out of scope now)

- A join-heavy reconciliation case.
- A thin FastAPI wrapper over the same loop core.
