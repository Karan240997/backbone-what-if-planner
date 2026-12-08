WITH aligned AS (
    SELECT source, destination, timestamp_utc, timezone($timezone, timestamp_utc) AS local_time,
           SUM(gbps) AS gbps
    FROM read_parquet($files, hive_partitioning = true)
    WHERE metric = 'hourly-demand'
    -- Keep both UTC observations when the local fall-back hour repeats.
    GROUP BY source, destination, timestamp_utc, local_time
),
daily_ranked AS (
    SELECT source, destination, local_time::date AS local_day, gbps,
           ROW_NUMBER() OVER (
               PARTITION BY source, destination, local_time::date
               ORDER BY gbps DESC, timestamp_utc
           ) AS busy_hour_rank,
           COUNT(*) OVER (
               PARTITION BY source, destination, local_time::date
           ) AS available_hours,
           BOOL_AND(date_trunc('hour', local_time) = local_time) OVER (
               PARTITION BY source, destination, local_time::date
           ) AS valid_hour_grid
    FROM aligned
),
daily_peaks AS (
    SELECT source, destination, date_trunc('week', local_day)::date AS week_start, gbps
    FROM daily_ranked
    WHERE busy_hour_rank = 1
      AND valid_hour_grid
      AND available_hours = date_diff(
          'hour',
          timezone($timezone, local_day::timestamp),
          timezone($timezone, (local_day + 1)::timestamp)
      )
)
SELECT source, destination, week_start, quantile_cont(gbps, 0.95) AS busy_hour_p95_gbps
FROM daily_peaks
GROUP BY source, destination, week_start
HAVING COUNT(*) = 7
ORDER BY source, destination, week_start
