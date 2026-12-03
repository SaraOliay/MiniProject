# Missing Value Policy

**Author:** Fatemeh Alborzi  
**US:** US-07 / PR-12  
**Date:** December 2, 2026

---

## What This Document Does

When we read the traffic violations CSV file, some rows have empty (missing) values in some columns. This document explains:
- What we do if a column is empty
- Why we make that choice

We have three options:
1. **Reject the whole row** - the row is not useful without this value
2. **Mark as "Unknown"** - the row is still good, but we don't know this value
3. **Set to NULL** - this means "we don't know", which is different from "False"

---

## Column Groups and Their Policies

### Group 1: Core Identity Columns (Must Have)

**Columns:** `violation_id`, `violation_date`, `fine_amount`, `violation_type`, `city`

**Decision:** **Reject the entire row**

**Why:**
- Without these columns, the row is broken and useless.
- We cannot analyze data without knowing WHAT happened, WHEN, WHERE, HOW MUCH.
- Putting fake values (like "Unknown") would break our analysis.

**Examples from the data:**
- Row 93: `violation_id` = TV000092, but `fine_amount` is empty → **REJECT**
- Row 307: `violation_id` = TV000306, but `violation_type` is empty → **REJECT**
- Row 402: `violation_id` = TV000400, but we find another row with the same ID → **REJECT** the second one (keep first)

### Group 2: Descriptive Columns (Nice to Have)

**Columns:** `district`, `vehicle_type`

**Decision:** **Replace with "Unknown"**

**Why:**
- These columns are optional (we can analyze data without them).
- The row is still valid even if we don't know the district or vehicle type.
- If we rejected rows, we would lose good data.

### Group 3: Boolean Status Column (Tricky!)

**Column:** `is_repeat_offender`

**Decision:** **Set to NULL** (not False, not "Unknown")

**Why:**
- Empty means "we don't know", NOT "definitely False".
- If we set it to False, we would say: "This driver is NOT a repeat offender", but we don't actually know!
- This would bias our analysis (we would miss real repeat offenders).

### Group 4: Geographic Columns (Location)

**Columns:** `latitude`, `longitude`

**Decision:**
- If **both are empty**: OK, set both to NULL
- If **only one is empty**: REJECT the row
- If **out of range**: REJECT the row

**Valid Range for Iran:**
- Latitude: 25 to 40 degrees North
- Longitude: 44 to 64 degrees East

---

## Reject Reasons (Full List)

| Reason Code | Meaning |
|---|---|
| `null_violation_id` | No violation ID |
| `null_violation_date` | No date |
| `null_fine_amount` | No fine amount |
| `null_violation_type` | No violation type |
| `null_city` | No city |
| `invalid_date` | Date cannot be read (bad format) |
| `invalid_fine_amount` | Fine is not a number |
| `negative_fine_amount` | Fine is negative |
| `invalid_latitude` | Latitude is not a number OR out of range |
| `invalid_longitude` | Longitude is not a number OR out of range |
| `incomplete_coordinates` | Only one of latitude/longitude is filled |
| `duplicate_violation_id` | Second row with same violation ID |
| `future_date` | Date is in the future |

---

## Real Data Results

After applying this policy to `traffic_violations.csv`:

**Rejected rows (8 total):**

| violation_id | Row | Reason |
|---|---|---|
| TV000092 | 93 | null_fine_amount |
| TV000212 | 213 | incomplete_coordinates |
| TV000306 | 307 | null_violation_type |
| TV000400 | 402 | duplicate_violation_id |
| TV000502 | 503 | negative_fine_amount |
| TV000603 | 604 | invalid_date |
| TV000704 | 705 | invalid_latitude |
| TV000805 | 806 | invalid_longitude |
