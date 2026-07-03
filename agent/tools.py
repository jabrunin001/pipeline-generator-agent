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
    env = {**os.environ, "DBT_PROFILES_DIR": str(DBT_DIR)}
    # --no-partial-parse: the loop writes schema.yml (contract tests) before the
    # model file exists. dbt's partial-parse cache can permanently orphan those
    # test nodes from that first parse ("depends on a node ... not found"),
    # silently dropping them from every later `dbt test` even after the model
    # is written. Forcing a full reparse each invocation avoids that false pass.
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
