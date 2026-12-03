-- Traffic violations warehouse (Person 2).
-- Clean rows come from the data contract (version 1.0).
-- district, latitude, and longitude are nullable. A blank coordinate is null,
-- not a range failure. Present coordinates must sit inside the padded Iran box
-- used by the contract defaults: latitude [24.5, 40.0], longitude [44.0, 63.5].

CREATE TABLE IF NOT EXISTS violations (
    violation_id TEXT PRIMARY KEY,
    violation_date TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    city TEXT NOT NULL,
    district TEXT,
    vehicle_type TEXT NOT NULL,
    violation_type TEXT NOT NULL,
    fine_amount NUMERIC(18, 2) NOT NULL,
    is_repeat_offender BOOLEAN NOT NULL,
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    CONSTRAINT violations_fine_amount_nonnegative CHECK (fine_amount >= 0),
    CONSTRAINT violations_latitude_range CHECK (
        latitude IS NULL OR (latitude >= 24.5 AND latitude <= 40.0)
    ),
    CONSTRAINT violations_longitude_range CHECK (
        longitude IS NULL OR (longitude >= 44.0 AND longitude <= 63.5)
    )
);

CREATE INDEX IF NOT EXISTS idx_violations_city_district
    ON violations (city, district);

CREATE INDEX IF NOT EXISTS idx_violations_violation_type
    ON violations (violation_type);

CREATE INDEX IF NOT EXISTS idx_violations_vehicle_type
    ON violations (vehicle_type);

CREATE INDEX IF NOT EXISTS idx_violations_violation_date
    ON violations (violation_date);

CREATE INDEX IF NOT EXISTS idx_violations_fine_amount
    ON violations (fine_amount);

CREATE INDEX IF NOT EXISTS idx_violations_repeat_offender
    ON violations (is_repeat_offender);

-- Raw cells are stored as text because rejected rows are not valid facts.
-- row_fingerprint hashes the raw cells and reject_reason, not rejected_at,
-- so loading the same rejected file again inserts nothing.
CREATE TABLE IF NOT EXISTS rejected_records (
    rejected_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    violation_id TEXT,
    violation_date TEXT,
    city TEXT,
    district TEXT,
    vehicle_type TEXT,
    violation_type TEXT,
    fine_amount TEXT,
    is_repeat_offender TEXT,
    latitude TEXT,
    longitude TEXT,
    reject_reason TEXT NOT NULL,
    rejected_at TIMESTAMPTZ NOT NULL,
    row_fingerprint CHAR(64) NOT NULL,
    CONSTRAINT rejected_records_fingerprint_unique UNIQUE (row_fingerprint)
);

CREATE INDEX IF NOT EXISTS idx_rejected_records_reason
    ON rejected_records (reject_reason);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ,
    input_path TEXT NOT NULL,
    rows_read INTEGER NOT NULL DEFAULT 0,
    rows_valid INTEGER NOT NULL DEFAULT 0,
    rows_rejected INTEGER NOT NULL DEFAULT 0,
    rows_inserted INTEGER NOT NULL DEFAULT 0,
    rows_already_present INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    error_message TEXT,
    CONSTRAINT pipeline_runs_status_check CHECK (
        status IN ('running', 'success', 'failed')
    ),
    CONSTRAINT pipeline_runs_counts_nonnegative CHECK (
        rows_read >= 0
        AND rows_valid >= 0
        AND rows_rejected >= 0
        AND rows_inserted >= 0
        AND rows_already_present >= 0
    ),
    CONSTRAINT pipeline_runs_finished_check CHECK (
        (status = 'running' AND finished_at IS NULL)
        OR (status IN ('success', 'failed') AND finished_at IS NOT NULL)
    ),
    CONSTRAINT pipeline_runs_error_check CHECK (
        (status = 'failed' AND error_message IS NOT NULL)
        OR (status <> 'failed' AND error_message IS NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_pipeline_runs_started_at
    ON pipeline_runs (started_at DESC);
