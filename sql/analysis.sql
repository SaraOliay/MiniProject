-- Answers for the eleven analysis questions.
-- Areas are always (city, district). District names repeat across cities,
-- so a district by itself is not an area.
-- Each statement is named with "-- name:" so src.db.run_queries can save one CSV.

-- name: 01_total_violations
-- Question 1. How many valid violations are stored?
SELECT COUNT(*) AS total_violations
FROM violations;

-- name: 02_most_common_violation_type
-- Question 2. Which violation type occurs most often? Ties are all returned.
WITH type_counts AS (
    SELECT
        violation_type,
        COUNT(*) AS violation_count
    FROM violations
    GROUP BY violation_type
),
ranked AS (
    SELECT
        violation_type,
        violation_count,
        RANK() OVER (ORDER BY violation_count DESC) AS type_rank
    FROM type_counts
)
SELECT
    violation_type,
    violation_count
FROM ranked
WHERE type_rank = 1
ORDER BY violation_type ASC;

-- name: 03_top_area
-- Question 3. Which (city, district) has the most violations? Ties are all returned.
WITH area_counts AS (
    SELECT
        city,
        district,
        COUNT(*) AS violation_count
    FROM violations
    GROUP BY city, district
),
ranked AS (
    SELECT
        city,
        district,
        violation_count,
        RANK() OVER (ORDER BY violation_count DESC) AS area_rank
    FROM area_counts
)
SELECT
    area_rank,
    city,
    district,
    violation_count
FROM ranked
WHERE area_rank = 1
ORDER BY city ASC, district ASC NULLS LAST;

-- name: 04_mean_fine_by_violation_type
-- Question 4. What is the mean fine for each violation type?
SELECT
    violation_type,
    ROUND(AVG(fine_amount), 2) AS mean_fine,
    COUNT(*) AS violation_count
FROM violations
GROUP BY violation_type
ORDER BY mean_fine DESC, violation_type ASC;

-- name: 05_monthly_trend
-- Question 5. How do violation counts and fines move month by month?
WITH monthly AS (
    SELECT
        TO_CHAR(violation_date, 'YYYY-MM') AS month,
        COUNT(*) AS violation_count,
        ROUND(AVG(fine_amount), 2) AS mean_fine,
        SUM(fine_amount) AS total_fine
    FROM violations
    GROUP BY TO_CHAR(violation_date, 'YYYY-MM')
)
SELECT
    month,
    violation_count,
    mean_fine,
    total_fine,
    SUM(violation_count) OVER (
        ORDER BY month
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS cumulative_violations,
    SUM(total_fine) OVER (
        ORDER BY month
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS cumulative_fine
FROM monthly
ORDER BY month ASC;

-- name: 06_vehicle_share
-- Question 6. What share of violations does each vehicle type account for?
WITH vehicle_counts AS (
    SELECT
        vehicle_type,
        COUNT(*) AS violation_count
    FROM violations
    GROUP BY vehicle_type
)
SELECT
    vehicle_type,
    violation_count,
    ROUND(
        violation_count::NUMERIC / SUM(violation_count) OVER (),
        6
    ) AS share
FROM vehicle_counts
ORDER BY violation_count DESC, vehicle_type ASC;

-- name: 07_top_5_areas
-- Question 7. Top 5 areas by violation count.
-- RANK keeps every area tied with 5th place (area_rank <= 5).
WITH area_counts AS (
    SELECT
        city,
        district,
        COUNT(*) AS violation_count
    FROM violations
    GROUP BY city, district
),
ranked AS (
    SELECT
        city,
        district,
        violation_count,
        RANK() OVER (ORDER BY violation_count DESC) AS area_rank
    FROM area_counts
)
SELECT
    area_rank,
    city,
    district,
    violation_count
FROM ranked
WHERE area_rank <= 5
ORDER BY area_rank ASC, city ASC, district ASC NULLS LAST;

-- name: 08_most_frequent_type_per_area
-- Question 8. Most frequent violation type inside each (city, district).
-- A count tie is broken by violation_type ascending so the row is stable.
WITH type_counts AS (
    SELECT
        city,
        district,
        violation_type,
        COUNT(*) AS violation_count
    FROM violations
    GROUP BY city, district, violation_type
),
ranked AS (
    SELECT
        city,
        district,
        violation_type,
        violation_count,
        ROW_NUMBER() OVER (
            PARTITION BY city, district
            ORDER BY violation_count DESC, violation_type ASC
        ) AS type_row
    FROM type_counts
)
SELECT
    city,
    district,
    violation_type,
    violation_count
FROM ranked
WHERE type_row = 1
ORDER BY city ASC, district ASC NULLS LAST;

-- name: 09_repeat_offender_mean_fine
-- Question 9. Mean fine for repeat offenders and for everyone else.
SELECT
    is_repeat_offender,
    COUNT(*) AS violation_count,
    ROUND(AVG(fine_amount), 2) AS mean_fine
FROM violations
GROUP BY is_repeat_offender
ORDER BY is_repeat_offender DESC;

-- name: 10_top_10_percent_fines
-- Question 10. Fines at or above the 90th percentile, including ties on the cutoff.
WITH cutoff AS (
    SELECT PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY fine_amount) AS fine_cutoff
    FROM violations
)
SELECT
    v.violation_id,
    v.city,
    v.district,
    v.violation_type,
    v.fine_amount,
    ROUND(c.fine_cutoff::NUMERIC, 2) AS fine_cutoff
FROM violations AS v
CROSS JOIN cutoff AS c
WHERE v.fine_amount::DOUBLE PRECISION >= c.fine_cutoff
ORDER BY v.fine_amount DESC, v.violation_id ASC;

-- name: 11_rejected_counts_by_reason
-- Question 11. How many rejected rows carry each reason segment?
-- A row can list several reasons joined by '|'. Each segment is counted once.
WITH reason_segments AS (
    SELECT BTRIM(segment) AS reject_reason
    FROM rejected_records
    CROSS JOIN LATERAL UNNEST(STRING_TO_ARRAY(reject_reason, '|')) AS segment
)
SELECT
    reject_reason,
    COUNT(*) AS rejected_count
FROM reason_segments
WHERE reject_reason <> ''
GROUP BY reject_reason
ORDER BY rejected_count DESC, reject_reason ASC;
