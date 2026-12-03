# Traffic violations pipeline (Person 1)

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
