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
