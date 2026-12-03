# MiniProject

End-to-end data pipeline for traffic violation records.

Person 1 owns extract, validate, clean, and the pandas analysis. Person 2 owns the database load and the SQL answers below.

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


---

## Person 1: cleaning pipeline

Person 1 reads the raw traffic-violations CSV, rejects bad rows, writes a clean CSV that matches [docs/DATA_CONTRACT.md](docs/DATA_CONTRACT.md), and saves pandas/NumPy analysis tables so they can be compared with SQL later.

Person 2 owns PostgreSQL, loading, Docker, and SQL. The `sql/` directory is only a placeholder. This part of the project does not connect to a database and does not contain passwords or secrets.

Fines are in Rials. Text is Persian, stored as UTF-8.

## Setup

Python 3.11 or newer. From this directory:

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
```

The raw file is `data/raw/traffic_violations.csv` (UTF-8 with a BOM). `data/sample/` holds a small clean example and a labelled dirty example. Those files are samples, not the dataset to load.

## How to run

```bash
./venv/bin/python -m src.main
```

The command prints `rows_read`, `rows_valid`, and `rows_rejected`, then one line per reject reason. The same lines are written to `logs/pipeline.log`, together with the column list, the string dtypes seen on read, and the empty-cell counts.

Useful overrides (each CLI flag wins over the environment variable of the same setting):

```bash
./venv/bin/python -m src.main \
  --fine-threshold 1000000 \
  --top-fine-quantile 0.9 \
  --lat-min 24.5 --lat-max 40 \
  --lon-min 44 --lon-max 63.5 \
  --as-of 2026-12-03T00:00:00Z
```

| Setting | Environment variable | Default |
| --- | --- | --- |
| Raw CSV | `TV_RAW_CSV` | `data/raw/traffic_violations.csv` |
| Clean CSV | `TV_CLEAN_CSV` | `data/processed/clean_violations.csv` |
| Rejected CSV | `TV_REJECTED_CSV` | `data/processed/rejected_records.csv` |
| Analysis directory | `TV_ANALYSIS_DIR` | `data/processed/analysis/` |
| Log directory | `TV_LOG_DIR` | `logs/` |
| Fine threshold (Rials) | `TV_FINE_THRESHOLD` | `1000000` |
| Top-tail quantile | `TV_TOP_FINE_QUANTILE` | `0.9` |
| Iran box | `TV_LAT_MIN`, `TV_LAT_MAX`, `TV_LON_MIN`, `TV_LON_MAX` | `24.5`, `40`, `44`, `63.5` |
| Reject timestamp | `TV_AS_OF` | current UTC time |

Relative paths are resolved from the current working directory. Built-in defaults are anchored at this repository.

Exit status `0` means the files were written. Status `1` means the raw file could not be read (missing, empty, or missing a contracted column). Status `2` means the configuration is inconsistent, for example a latitude minimum that is above the maximum. A failed run does not replace the previous output files.

## What a successful run writes

- `data/processed/clean_violations.csv` — rows that passed every rule, in the contract layout
- `data/processed/rejected_records.csv` — every other row, with `reject_reason` and `rejected_at`
- `data/processed/analysis/*.csv` and `analysis_summary.json` — the eleven questions, fine statistics, the threshold mask, and the coordinate split
- `logs/pipeline.log` — the log of this run (replaced each run)

`data/processed/` and `logs/` are gitignored.

## Assumptions

- The raw header is exactly the ten contracted columns. Extra columns are ignored and logged, not loaded. See the contract for how to adopt a new column.
- Extract reads every cell as text. The dtypes in the log are therefore pandas strings. The contract dtypes (`datetime`, `decimal`, `boolean`, `float`) are the types of the clean file.
- Timestamps are naive. The pipeline does not convert time zones.
- There is no upper bound on a fine. Zero is allowed. Negative is not.
- The default coordinate box is a padded window around Iran, not a legal boundary. It is configurable.
- `شهر نامشخص` and `نوع نامشخص` are real category values and stay in the clean file.
- A blank district, latitude, or longitude stays null. Nothing is imputed from another column, and there is no blanket fill.
- A duplicated `violation_id` rejects every copy. The two raw rows that share an id are different events, so keeping the first would be an arbitrary choice.
- `rejected_at` is "now" in UTC unless `--as-of` / `TV_AS_OF` is set. With a frozen timestamp, the same input produces the same output files.
- Analysis answers are computed from the clean rows, except reject counts and the invalid-coordinate list, which come from the rejected rows.
- Ties in "most common" results break by the category text in Unicode ascending order. Means and medians use NumPy and are rounded half-even to two decimal Rials.

## Expected behaviour for each detected error

| Detection | What happens |
| --- | --- |
| `duplicate_violation_id` | Every row with that id is written to `rejected_records.csv`. None of them appear in the clean file. |
| `invalid_date` | A non-empty date that is not `YYYY-MM-DD HH:MM:SS` is rejected. It is not coerced and it is not dropped quietly. |
| `negative_fine` | A numeric fine below zero is rejected. The original text, including the minus sign, stays in the rejected file. |
| `non_numeric_fine` | A non-empty fine that is not a finite number (for example `نامعتبر`) is rejected. A blank fine is not given this code. |
| `invalid_coordinates` | A present latitude or longitude that is not a number, or that sits outside the configured box, rejects the row. The original coordinate text is kept. |
| `missing_required_field` | A blank `violation_id`, `violation_date`, `city`, `vehicle_type`, `violation_type`, `fine_amount`, or `is_repeat_offender` rejects the row. The reason names the blank columns. |
| `invalid_boolean` | A non-empty repeat-offender token outside the documented vocabulary is rejected. It is not mapped to false. |
| Several of the above on one row | The row is rejected once. `reject_reason` joins the codes with `\|`. |
| Blank `district` | The row is kept. `district` is empty in the clean file. |
| Blank `latitude` or `longitude` | The row is kept when the other fields pass. The blank side is empty in the clean file and is listed under `missing_coordinates.csv`, not under invalid coordinates. |
| Unknown extra column | Warning in the log. The column is dropped. The run continues. |
| Empty file, or a header and no rows | The run stops with status 1 and the message says the file has no data rows. No output file is replaced. |
| Contracted column missing from the header | The run stops with status 1 and names the missing column. No output file is replaced. |

## Tests

```bash
./venv/bin/pytest --junitxml=reports/pytest-junit.xml | tee reports/pytest-summary.txt
```

The tests cover each validation and cleaning function, the analysis indicators, and the edge cases of an empty file, a missing column, an invalid date, a negative fine, and a duplicate id. `data/sample/sample_raw_dirty.csv` is the dirty fixture. `reports/pytest-junit.xml` is the JUnit report and `reports/pytest-summary.txt` is the text summary.

## Layout

```
data/raw/traffic_violations.csv
data/sample/                  samples for Person 2, not the real dataset
data/processed/               clean file, rejected file, analysis (generated)
docs/DATA_CONTRACT.md
src/                          config, extract, validate, clean, analysis, main
sql/                          empty on purpose (Person 2)
tests/
logs/                         generated
reports/                      pytest report
```
