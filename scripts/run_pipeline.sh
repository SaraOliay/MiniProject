#!/usr/bin/env bash
# Person 2 pipeline: wait for PostgreSQL, apply the schema, load, run SQL.
#
# Permissions (applied on exit, including after a failed run):
#   input CSV              444  r--r--r--  read-only; applied when this user owns the file.
#                                  The image already stores data/sample/sample_clean.csv as 444.
#   rejected CSV, if used  444  r--r--r--  read-only; it is an input, not an output
#   data/processed dirs    700  rwx------  owner can read, write, and enter
#   data/processed files   600  rw-------  owner can read and write
#   logs dirs              700  rwx------
#   logs files             600  rw-------
# The clean CSV is an input, so it is set back to 444 after the output chmod
# when it lives under data/processed.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT}"

mkdir -p logs data/processed/sql_results

if [[ -f data/processed/clean_violations.csv ]]; then
  INPUT_FILE="data/processed/clean_violations.csv"
else
  INPUT_FILE="data/sample/sample_clean.csv"
fi

REJECTED_ARGS=()
if [[ -f data/processed/rejected_records.csv ]]; then
  REJECTED_ARGS=(--rejected data/processed/rejected_records.csv)
fi

apply_permissions() {
  if [[ -d data/processed ]]; then
    find data/processed -type d -exec chmod 700 {} \; || true
    find data/processed -type f -exec chmod 600 {} \; || true
  fi
  if [[ -d logs ]]; then
    find logs -type d -exec chmod 700 {} \; || true
    find logs -type f -exec chmod 600 {} \; || true
  fi
  # chmod only works for files this user owns. The image copy of the sample
  # is already mode 444, owned by root, when Compose runs the app as the host uid.
  if [[ -n "${INPUT_FILE:-}" && -O "${INPUT_FILE}" ]]; then
    chmod 444 "${INPUT_FILE}"
  fi
  if [[ -O data/processed/rejected_records.csv ]]; then
    chmod 444 data/processed/rejected_records.csv
  fi
}

trap 'status=$?; apply_permissions; exit "${status}"' EXIT

echo "waiting for database"
python -m src.db.connection

echo "applying schema"
python -m src.db.schema

echo "loading ${INPUT_FILE}"
python -m src.db.load --input "${INPUT_FILE}" "${REJECTED_ARGS[@]}"

echo "running analysis queries"
python -m src.db.run_queries

echo "pipeline finished"
