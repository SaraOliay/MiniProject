# Samples, not the real dataset

These two files are fixtures for Person 2 and for the tests. Do not load them as the traffic-violations fact table. The real input is `data/raw/traffic_violations.csv` (1,200 data rows). The real clean output is `data/processed/clean_violations.csv`, produced by `python -m src.main`.

Both samples are UTF-8, comma-separated, with a header. `sample_clean.csv` follows [docs/DATA_CONTRACT.md](../../docs/DATA_CONTRACT.md) version 1.0. `sample_raw_dirty.csv` is raw-shaped and is supposed to contain bad rows.

## sample_clean.csv

20 rows taken from real raw ids after the Person 1 cleaning rules. Sorted by `violation_id`.

| violation_id | Why it is in the sample |
| --- | --- |
| TV000001, TV000002, TV000003, TV000004, TV000005, TV000006 | Ordinary valid rows (Mashhad, Tehran, Karaj, and others) |
| TV000010, TV000011, TV000014, TV000015, TV000018, TV000019 | More valid rows, including a repeat offender |
| TV000013 | Valid, with a null `district` |
| TV000028, TV000030, TV000032, TV000037 | Valid rows with other vehicle types |
| TV000212 | Valid, with a null `latitude` |
| TV000906 | Valid category value `شهر نامشخص` (kept, not rejected) |
| TV001007 | Valid category value `نوع نامشخص` (kept, not rejected) |

## sample_raw_dirty.csv

15 rows. Thirteen are rejected by the rules in the contract. Two are valid edge cases so the difference between "bad" and "nullable" is visible. Expected results below use the default Iran box and the boolean vocabulary in the contract.

| Rows | Expected result | Reason |
| --- | --- | --- |
| Both `TV000400` rows | Reject both | `duplicate_violation_id`. The two events differ; neither is kept. |
| `TV000603` | Reject | `invalid_date` (`تاریخ نامعتبر`) |
| `TV000502` | Reject | `negative_fine` |
| `TV000704` | Reject | `invalid_coordinates` (latitude 95) |
| `TV000805` | Reject | `invalid_coordinates` (longitude 210) |
| `TV000092` | Reject | `missing_required_field:fine_amount` |
| `TV000058` | Reject | `missing_required_field:vehicle_type` |
| `TV000306` | Reject | `missing_required_field:violation_type` |
| `TV000144` | Reject | `missing_required_field:is_repeat_offender` |
| `SAMP-NONNUM` | Reject | `non_numeric_fine` (`نامعتبر`) |
| Blank `violation_id` | Reject | `missing_required_field:violation_id` |
| `SAMP-NOCITY` | Reject | `missing_required_field:city` |
| `TV000212` | Keep | Latitude is empty. That is null, not an invalid coordinate. |
| `SAMP-NORM` | Keep | Leading space, Arabic `ك`/`ي`, Persian digits in the fine, and `بله` are cleaned, not rejected. Clean city is `کرج`, vehicle `سواری`, type `سرعت غیرمجاز`, fine `1200000.00`, repeat offender `true`. |

The first eleven problem rows are copied from the real raw file (the duplicate contributes two rows). `SAMP-NONNUM`, the blank id, `SAMP-NOCITY`, and `SAMP-NORM` are labelled synthetic rows.
