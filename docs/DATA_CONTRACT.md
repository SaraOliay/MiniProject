# Data contract

Version: **1.0**

This is the schema Person 2 loads. The clean file is the only fact table this pipeline publishes. Analysis files are separate extracts for comparison with SQL later. They are not part of the fact-table load.

Person 1 writes files. Person 1 does not create tables, run SQL, or start Docker.

## Clean file

| Item | Value |
| --- | --- |
| Path | `data/processed/clean_violations.csv` |
| Encoding | UTF-8, no byte-order mark |
| Separator | comma |
| Line ending | LF |
| Header | required, names below, this order |
| Quoting | standard CSV (a field is quoted only when it contains a comma, quote, or newline) |
| Row order | `violation_id` ascending |
| Primary key | `violation_id` is unique in this file |

Nulls are empty fields. The file does not contain the text `NULL` or `NaN`.

### Columns

| Column | Logical type | Nullable | Lexical form | Rules |
| --- | --- | --- | --- | --- |
| `violation_id` | string | no | trimmed source id | Unique. Not rewritten apart from trimming. |
| `violation_date` | datetime | no | `YYYY-MM-DDTHH:MM:SS` | Naive local time. No timezone conversion and no offset suffix. |
| `city` | string | no | trimmed, normalized text | See normalization below. |
| `district` | string | yes | trimmed, normalized text, or empty | Empty means null. Not imputed. |
| `vehicle_type` | string | no | trimmed, normalized text | |
| `violation_type` | string | no | trimmed, normalized text | |
| `fine_amount` | decimal(18,2) | no | digits, dot, exactly two fractional digits | Rials. `>= 0`. No thousands separator. No currency symbol. |
| `is_repeat_offender` | boolean | no | `true` or `false` | Lower case. |
| `latitude` | float | yes | decimal degrees, up to 6 fractional digits, trailing zeros removed, or empty | When present, inside the coordinate range below. A whole number is written with `.0`. |
| `longitude` | float | yes | same as latitude | Same rule. |

`sample_clean.csv` is a 20-row illustration of this file. It is not the dataset to load.

### Coordinate range

A present coordinate must fall inside this inclusive box (defaults; override with the CLI or environment):

| Bound | Default | Environment | CLI |
| --- | --- | --- | --- |
| minimum latitude | 24.5 | `TV_LAT_MIN` | `--lat-min` |
| maximum latitude | 40.0 | `TV_LAT_MAX` | `--lat-max` |
| minimum longitude | 44.0 | `TV_LON_MIN` | `--lon-min` |
| maximum longitude | 63.5 | `TV_LON_MAX` | `--lon-max` |

The box is a padded geographic window around Iran used only as a data check. It is not an official border. A blank coordinate is null, not a range failure. A non-numeric coordinate is a range failure.

### Text normalization applied before the clean file is written

- Trim spaces.
- `ي` (U+064A) and `ى` (U+0649) become `ی` (U+06CC).
- `ك` (U+0643) becomes `ک` (U+06A9).
- Persian digits `۰-۹` and Arabic-Indic digits `٠-٩` become `0-9`.
- Tatweel is removed. Internal half-space (ZWNJ) is kept.
- `آ`, `أ`, and `إ` are not folded.

### Boolean vocabulary accepted from the raw file

`true`, `false`, `1`, `0`, `yes`, `no`, `y`, `n`, `t`, `f` (any Latin case), `بله`, `خیر`.

Anything else that is non-empty is rejected. Empty is a missing required field.

### Raw date vocabulary

`YYYY-MM-DD HH:MM:SS`, after digit folding. No other pattern is accepted. The clean file rewrites the space as `T`.

## Rejected file

| Item | Value |
| --- | --- |
| Path | `data/processed/rejected_records.csv` |
| Encoding | UTF-8, no BOM |
| Separator | comma |
| Line ending | LF |
| Row order | order of the raw file |

Columns, in order:

1. Every raw column, in the clean-file order: `violation_id`, `violation_date`, `city`, `district`, `vehicle_type`, `violation_type`, `fine_amount`, `is_repeat_offender`, `latitude`, `longitude`
2. `reject_reason` (string, not null)
3. `rejected_at` (string, not null, UTC `YYYY-MM-DDTHH:MM:SSZ`)

Raw cells are copied after CSV parsing. They are not normalized, so a negative fine still shows the minus sign and an unparseable date still shows the original text. `reject_reason` can contain a comma (a list of missing field names). Use a CSV parser.

`rejected_at` is the pipeline run time. Set `TV_AS_OF` or `--as-of` to freeze it. It is the only field that changes between two runs of the same input when the timestamp is left at "now".

When several rules fail, `reject_reason` joins the segments with `|` in this order:

1. `missing_required_field:<fields>`
2. `duplicate_violation_id`
3. `invalid_date`
4. `negative_fine` or `non_numeric_fine`
5. `invalid_coordinates`
6. `invalid_boolean`

`<fields>` is a comma-separated list in the required-field order below. The row appears once. Analysis counts each segment, so the sum of reason counts can exceed the number of rejected rows.

### Required and nullable raw fields

Required (blank, after trim and text normalization, rejects the row):

`violation_id`, `violation_date`, `city`, `vehicle_type`, `violation_type`, `fine_amount`, `is_repeat_offender`

Nullable (blank becomes null, row can still be clean):

`district`, `latitude`, `longitude`

A blank required field is reported as `missing_required_field`, not also as `invalid_date` or `non_numeric_fine`. Those two reasons mean the cell was present and unusable.

### Duplicate ids

If a non-empty `violation_id` appears more than once, every copy is rejected with `duplicate_violation_id`. Blank ids are not treated as duplicates of each other. The clean file therefore has unique ids. This dataset's duplicated id refers to two different events, so keeping one of them would publish an arbitrary row.

### Reason codes

| Code | Meaning |
| --- | --- |
| `missing_required_field` | One or more required cells are blank. |
| `duplicate_violation_id` | The id occurs on more than one row. All copies are rejected. |
| `invalid_date` | The date cell is non-empty and is not `YYYY-MM-DD HH:MM:SS`. |
| `negative_fine` | The fine parses as a number and is `< 0`. |
| `non_numeric_fine` | The fine cell is non-empty and is not a finite number. |
| `invalid_coordinates` | A present latitude or longitude is non-numeric or outside the box. |
| `invalid_boolean` | The repeat-offender cell is non-empty and not in the vocabulary above. |

## What happens if a new column is added

A column in the raw file that is not in the list above does **not** fail the run.

- The column name is logged as a warning.
- It is dropped before validation.
- It is not written to `clean_violations.csv`.
- It is not written to `rejected_records.csv`.

Person 2 can keep loading the same header. The value is not stored anywhere in Person 1's outputs, so it will be lost until the contract changes.

To keep a new column:

1. Bump the version at the top of this document.
2. Add the column name, type, nullability, range, and position to the tables above.
3. Add the name to `RAW_COLUMNS` in `src/config.py` (and to `REQUIRED_FIELDS` or `NULLABLE_FIELDS`).
4. Person 2 updates the loader in the same change.

Removing a contracted column is different: extract fails, the process exits with status 1, and the previous output files are left as they were.

An empty file, or a header with no data rows, also fails the run before any output is written.

## Values that are kept on purpose

`شهر نامشخص` and `نوع نامشخص` are ordinary non-empty categories. They are not rejected and they are not replaced. A blank district and a blank coordinate are kept as nulls.

## Analysis extracts

Written to `data/processed/analysis/` after a successful run. CSV encoding and separators match the clean file. Money columns use two decimal places. `share` uses six decimal places. These files describe **valid rows only**, except `invalid_coordinates.csv` and `rejected_counts_by_reason.csv`, which describe rejected rows.

| File | Columns | Rule |
| --- | --- | --- |
| `counts_by_violation_type.csv` | `violation_type`, `count` | Count descending, name ascending. |
| `counts_by_district.csv` | `district`, `count` | Includes a blank district when the clean file has null districts. |
| `counts_by_vehicle_type.csv` | `vehicle_type`, `count` | |
| `counts_by_month.csv` | `month`, `count` | `month` is `YYYY-MM`, sorted chronologically. |
| `fine_summary.csv` | `stat`, `value` | `mean`, `median`, `min`, `max` of `fine_amount` via NumPy. Half-even rounding to 2 decimals. |
| `mean_fine_by_violation_type.csv` | `violation_type`, `mean_fine`, `count` | Mean descending, name ascending. |
| `monthly_trend.csv` | `month`, `count`, `mean_fine`, `total_fine` | Chronological. |
| `vehicle_share.csv` | `vehicle_type`, `count`, `share` | `share = count / valid rows`, rounded to 6 decimals. The rounded shares can sum to a value within a few millionths of 1. |
| `top5_districts.csv` | `rank`, `district`, `count` | Blank district is excluded. Ties break by name ascending. |
| `most_frequent_type_per_district.csv` | `district`, `violation_type`, `count` | Includes a blank district group. Ties break by `violation_type` ascending. |
| `repeat_offender_mean_fine.csv` | `is_repeat_offender`, `count`, `mean_fine` | `true` and `false`. |
| `top_10_percent_fines.csv` | `violation_id`, `violation_type`, `district`, `fine_amount` | `fine_amount >= cutoff`, where `cutoff` is the linear NumPy quantile at `TV_TOP_FINE_QUANTILE` (default `0.9`), rounded to 2 decimals. |
| `fines_above_threshold.csv` | `violation_id`, `violation_type`, `fine_amount` | NumPy mask `fine_amount > TV_FINE_THRESHOLD` (default `1000000` Rials). Equal to the threshold is not included. |
| `invalid_coordinates.csv` | `violation_id`, `latitude`, `longitude`, `reject_reason` | Rejected rows whose reason contains `invalid_coordinates`. Coordinates are the original text. |
| `missing_coordinates.csv` | `violation_id`, `latitude`, `longitude` | Clean rows with a null latitude or longitude. |
| `rejected_counts_by_reason.csv` | `reason`, `count` | One row per full reason segment. |
| `analysis_summary.json` | object | The same answers, including both segment counts and base-reason counts. UTF-8, Persian kept as Persian. |

`analysis_summary.json` keys used for the eleven questions:

1. `questions.total_valid_violations`
2. `questions.most_common_violation_type`
3. `questions.top_district` (blank district excluded)
4. `questions.mean_fine_by_violation_type`
5. `questions.monthly_trend`
6. `questions.vehicle_share`
7. `questions.top_5_districts`
8. `questions.most_frequent_type_per_district`
9. `questions.repeat_offender_vs_others_mean_fine`
10. `questions.top_10_percent_fines` (`cutoff_rials` and `count`; the rows are in the CSV)
11. `questions.rejected_counts_by_reason` and `questions.rejected_counts_by_base_reason`

The JSON also records `rows_read`, `rows_valid`, `rows_rejected`, the threshold, the quantile method (`linear`), and the coordinate bounds that were in force.
