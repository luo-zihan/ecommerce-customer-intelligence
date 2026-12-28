-- D. Geolocation full-row duplicates (excess rows beyond first occurrence); zip prefix NOT assumed unique
SELECT
  (SELECT COUNT(*) FROM raw_geolocation) AS total_rows,
  (SELECT COUNT(*) FROM (SELECT 1 FROM raw_geolocation GROUP BY geolocation_zip_code_prefix, geolocation_lat, geolocation_lng, geolocation_city, geolocation_state)) AS distinct_full_rows,
  (SELECT COUNT(*) FROM raw_geolocation) - (SELECT COUNT(*) FROM (SELECT 1 FROM raw_geolocation GROUP BY geolocation_zip_code_prefix, geolocation_lat, geolocation_lng, geolocation_city, geolocation_state)) AS excess_full_dup_rows,
  (SELECT COUNT(DISTINCT geolocation_zip_code_prefix) FROM raw_geolocation) AS distinct_zip_prefixes;
