# MiniProject

End-to-end data pipeline for traffic violation records.

Person 1 owns extract, validate, clean, and the pandas analysis. That code is not in this branch. Person 2 owns the database load and the SQL answers below.

The loader reads a clean CSV that already follows the data contract. It does not clean or reject rows. The full clean file will be `data/processed/clean_violations.csv` (1,190 data rows). Rejected rows will be `data/processed/rejected_records.csv` (the raw columns, plus `reject_reason` and `rejected_at`). Until those files exist, the pipeline loads `data/sample/sample_clean.csv`.

`district` is nullable. `latitude` and `longitude` are nullable independently. A present coordinate must fall inside the contract's padded Iran box: latitude 24.5 to 40.0, longitude 44.0 to 63.5. Areas in the SQL are always `(city, district)`, because the same district name is used in more than one city.

## Architecture

```
sql/schema.sql              violations, rejected_records, pipeline_runs
sql/analysis.sql            the 11 questions, one named statement each
src/db/config.py            DB_* settings from the environment only
src/db/connection.py        connect, log, retry transient failures
src/db/load.py              idempotent COPY-style insert and pipeline_runs
src/db/run_queries.py       write data/processed/sql_results/*.csv
scripts/run_pipeline.sh     wait, schema, load, queries, permissions
Dockerfile                  application image
docker-compose.yml          app + postgres
```

`violations.violation_id` is the primary key. A reload uses `INSERT ... ON CONFLICT (violation_id) DO NOTHING` inside one transaction, so the stored row is left as it was. Rejected rows use a fingerprint of the raw cells and `reject_reason` (not `rejected_at`), so the same rejected file also inserts nothing the second time.

`pipeline_runs` stores the start and finish time, the input path, rows read, rows valid, rows rejected, rows inserted, rows already present, and a status of `running`, `success`, or `failed`.

The analysis script uses CTEs and the window functions `RANK`, `ROW_NUMBER`, and `SUM(...) OVER`. Question 7 keeps every area whose `RANK` is 5 or better, so a tie for 5th place stays in the result. Question 10 keeps every fine greater than or equal to `PERCENTILE_CONT(0.9)`.

## Environment variables

The Python code reads the process environment. It does not open a `.env` file. Docker Compose does, from the env file named below.

| Variable | Required | Role |
| --- | --- | --- |
| `DB_HOST` | yes | Database host. Compose sets this to `db` for the app service. Use `localhost` when a test on the host uses the published port. |
| `DB_PORT` | yes | Port. `5432` inside the compose network. |
| `DB_NAME` | yes | Database name. Also used as `POSTGRES_DB`. |
| `DB_USER` | yes | Login. Also used as `POSTGRES_USER`. |
| `DB_PASSWORD` | yes | Login password. Also used as `POSTGRES_PASSWORD`. Never commit it. |
| `DB_CONNECT_ATTEMPTS` | no | Attempts before giving up. Default `5`. |
| `DB_CONNECT_BACKOFF_SECONDS` | no | First wait, then doubled. Default `0.5`. |
| `DB_CONNECT_TIMEOUT` | no | Seconds for one attempt. Default `5`. |

## Run

```bash
cp .env.example .env
```

Set `DB_PASSWORD` in `.env`. Set `HOST_UID` and `HOST_GID` to the output of `id -u` and `id -g` so the mode `600` result files belong to you. `.env` is gitignored.

One command:

```bash
docker compose up --build
```

Compose starts Postgres, waits until `pg_isready` succeeds, then starts the app with `DB_HOST=db`. The app waits for a connection, applies `sql/schema.sql`, loads the clean CSV, and writes one CSV per question under `data/processed/sql_results/`. A second `docker compose up --build` inserts no new violation rows.

Load or query a file yourself from the repo root, with the variables exported:

```bash
python -m src.db.load --input data/sample/sample_clean.csv
python -m src.db.run_queries
```

Optional rejected file:

```bash
python -m src.db.load \
  --input data/processed/clean_violations.csv \
  --rejected data/processed/rejected_records.csv
```

## What happens on each error

**Connection failure.** Each failed attempt is logged with host, port, database, and user. The password is not logged. Transient errors (connection refused, timeout, the server restarting) are retried `DB_CONNECT_ATTEMPTS` times with exponential backoff. Authentication failures and a missing database are not retried. When the attempts are used up the command exits 1 and nothing is inserted. The message looks like: `Could not connect to PostgreSQL at db:5432/traffic_violations as user pipeline after 5 attempt(s).`

**Duplicate id on reload.** This is not an error. The primary key is already there, `ON CONFLICT DO NOTHING` skips the row, and the command exits 0. `rows_inserted` is 0 and `rows_already_present` equals the number of clean rows. The original stored values stay in place. A duplicate `violation_id` inside one clean file is a broken contract: the load exits 1, the insert is rolled back, and `pipeline_runs.status` is `failed`.

**Bad input path.** The command checks the path before it opens a connection. It prints `error: input file not found: ...` and exits 2. A missing `--rejected` path does the same and does not connect.

## Permissions

`scripts/run_pipeline.sh` sets these modes on the way out, including when a later step fails:

| Path | Mode | Meaning |
| --- | --- | --- |
| Input CSV | `444` | Read-only for owner, group, and others |
| Rejected CSV, when it is loaded | `444` | Read-only input |
| `data/processed/` directories | `700` | Only the owner can read, write, and enter |
| Files written under `data/processed/` | `600` | Only the owner can read and write |
| `logs/` directories | `700` | Only the owner can read, write, and enter |
| Log files | `600` | Only the owner can read and write |

If the clean file is `data/processed/clean_violations.csv`, the script still leaves that input at `444` after the output files are set to `600`.

## Tests

```bash
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
```

Config, retry, CSV, and SQL-text tests always run. The load test and the pandas cross-check talk to a real Postgres and are skipped unless `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD` are set. From the host, after Compose has published the port:

```bash
DB_HOST=localhost DB_PORT=5432 DB_NAME=traffic_violations \
  DB_USER=pipeline DB_PASSWORD=... \
  .venv/bin/pytest
```

The cross-check compares the SQL total, the count by `violation_type`, and the mean fine by type with pandas on the same CSV.
