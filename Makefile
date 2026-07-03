.PHONY: install test demo clean

install:
	pip install -e ".[dev]"

test:
	pytest -q

demo:
	pipeline-agent generate trades

clean:
	rm -rf dbt_project/target dbt_project/logs dbt_project/*.duckdb dbt_project/models/staging/stg_trades.*
