# US-12 / PR-24 — Cross-Check: SQL ↔ Pandas ↔ Excel

**Author:** Fatemeh Alborzi  
**US:** US-12 / PR-24  
**Date:** December 2, 2026

---

## Overview

We validate the pipeline by comparing results from **three independent methods:**
1. **SQL queries** (source of truth from PostgreSQL database)
2. **Pandas** (Python library for data analysis)
3. **Excel** (spreadsheet, manual calculations)

If all three match, we know our pipeline is correct.

---

## Part 1: Why Cross-Check?

| Method | Strength | Weakness |
|---|---|---|
| **SQL** | Direct from database, most authoritative | Requires database access |
| **Pandas** | Python code, reproducible, easy to debug | Different from SQL (can have rounding differences) |
| **Excel** | Easy to understand, non-technical reviewers can verify | Manual work, prone to copy-paste errors |

---

## Part 2: Metrics to Cross-Check

### Group 1: Counts (Must Match Exactly)

**Total Violations**
