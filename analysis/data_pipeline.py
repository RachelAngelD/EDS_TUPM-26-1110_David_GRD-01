
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd


# ==================================================
# CONFIGURATION
# ==================================================

DATA_FOLDER = Path("data/halfhourly_dataset")
TEMP_FOLDER = Path("outputs/duckdb_temp")

MEMORY_LIMIT = "4GB"
SAMPLE_SIZE = 200_000
THREADS = 4


# ==================================================
# 1. DESCRIPTIVE STATISTICS
# ==================================================

def calculate_statistics(series):
    """Calculate descriptive statistics and IQR outliers."""

    series = pd.to_numeric(
        series,
        errors="coerce"
    ).dropna()

    if series.empty:
        return {}

    q1 = series.quantile(0.25)
    q3 = series.quantile(0.75)
    iqr = q3 - q1

    return {
        "count": int(series.count()),
        "mean": float(np.mean(series)),
        "median": float(np.median(series)),
        "standard_deviation": float(np.std(series, ddof=0)),
        "variance": float(np.var(series, ddof=0)),
        "minimum": float(series.min()),
        "maximum": float(series.max()),
        "skewness": float(series.skew()),
        "q1": float(q1),
        "q3": float(q3),
        "iqr": float(iqr),
        "outlier_count": int(
            (
                (series < q1 - 1.5 * iqr) |
                (series > q3 + 1.5 * iqr)
            ).sum()
        )
    }


# ==================================================
# 2. LOAD RAW DATA
# ==================================================

def load_data(max_files=None, selected_year=2013):
    """
    Connect to DuckDB and scan the selected CSV files.

    Raw columns are initially read as VARCHAR so that
    missing and invalid values can be audited before
    numeric and timestamp conversion.
    """

    files = sorted(DATA_FOLDER.glob("*.csv"))

    if max_files is not None:
        files = files[:max_files]

    if not files:
        raise FileNotFoundError(
            f"No CSV files found in {DATA_FOLDER}"
        )

    TEMP_FOLDER.mkdir(
        parents=True,
        exist_ok=True
    )

    connection = duckdb.connect(database=":memory:")

    try:
        connection.execute(
            f"SET memory_limit = '{MEMORY_LIMIT}'"
        )

        connection.execute(
            f"SET threads = {THREADS}"
        )

        temp_path = TEMP_FOLDER.resolve().as_posix().replace("'", "''")

        connection.execute(
            f"SET temp_directory = '{temp_path}'"
        )

        file_list = "[" + ",".join(
            "'" +
            str(file.resolve()).replace("\\", "/").replace("'", "''") +
            "'"
            for file in files
        ) + "]"

        connection.execute(f"""
            CREATE VIEW raw_readings AS
            SELECT *
            FROM read_csv(
                {file_list},
                columns={{
                    'LCLid': 'VARCHAR',
                    'tstp': 'VARCHAR',
                    'energy(kWh/hh)': 'VARCHAR'
                }},
                header=true,
                union_by_name=true,
                ignore_errors=true
            )
        """)

        connection.execute(f"""
            CREATE VIEW cleaned_readings AS
            SELECT
                TRIM(CAST(LCLid AS VARCHAR)) AS household_id,

                TRY_CAST(tstp AS TIMESTAMP) AS timestamp,

                TRY_CAST("energy(kWh/hh)" AS DOUBLE)
                    AS energy_kwh_hh

            FROM raw_readings

            WHERE LCLid IS NOT NULL
              AND TRIM(CAST(LCLid AS VARCHAR)) <> ''

              AND TRY_CAST(tstp AS TIMESTAMP) >=
                  TIMESTAMP '{selected_year}-01-01'

              AND TRY_CAST(tstp AS TIMESTAMP) <
                  TIMESTAMP '{selected_year + 1}-01-01'

              AND TRY_CAST("energy(kWh/hh)" AS DOUBLE) IS NOT NULL

              AND TRY_CAST("energy(kWh/hh)" AS DOUBLE) >= 0
        """)

        return connection, len(files)

    except Exception:
        connection.close()
        raise


# ==================================================
# 3. RAW DATA CLEANING AUDIT
# ==================================================

def calculate_cleaning_audit(connection, selected_year):
    """
    Calculate raw data-quality indicators and mutually
    exclusive exclusion reasons.

    Raw quality indicators may overlap because one row
    can have more than one data-quality issue.

    Exclusion categories are mutually exclusive. Each
    excluded row is assigned exactly one primary reason.

    Duplicate records are counted separately and are
    not removed from the cleaned dataset.
    """

    print("\nAuditing raw dataset quality...")

    audit = connection.execute("""
        WITH classified AS (
            SELECT
                *,

                TRIM(CAST(LCLid AS VARCHAR))
                    AS household_value,

                TRIM(CAST(tstp AS VARCHAR))
                    AS timestamp_value,

                TRIM(CAST("energy(kWh/hh)" AS VARCHAR))
                    AS energy_value,

                TRY_CAST(tstp AS TIMESTAMP)
                    AS parsed_timestamp,

                TRY_CAST("energy(kWh/hh)" AS DOUBLE)
                    AS parsed_energy

            FROM raw_readings
        )

        SELECT

            -- --------------------------------------
            -- RAW DATA QUALITY INDICATORS
            -- These counts may overlap.
            -- --------------------------------------

            COUNT(*) AS raw_rows_read,

            COUNT(*) FILTER (
                WHERE LCLid IS NULL
                   OR household_value = ''
            ) AS missing_household_ids,

            COUNT(*) FILTER (
                WHERE tstp IS NULL
                   OR timestamp_value = ''
            ) AS missing_timestamps,

            COUNT(*) FILTER (
                WHERE tstp IS NOT NULL
                  AND timestamp_value <> ''
                  AND parsed_timestamp IS NULL
            ) AS invalid_timestamps,

            COUNT(*) FILTER (
                WHERE "energy(kWh/hh)" IS NULL
                   OR energy_value = ''
            ) AS missing_energy_values,

            COUNT(*) FILTER (
                WHERE "energy(kWh/hh)" IS NOT NULL
                  AND energy_value <> ''
                  AND parsed_energy IS NULL
            ) AS invalid_energy_values,

            COUNT(*) FILTER (
                WHERE parsed_energy < 0
            ) AS negative_energy_values,

            COUNT(*) FILTER (
                WHERE parsed_timestamp IS NOT NULL
                  AND YEAR(parsed_timestamp) <> ?
            ) AS outside_selected_year,

            COUNT(*) FILTER (
                WHERE parsed_energy IS NOT NULL
            ) AS successfully_parsed_energy_values,

            -- --------------------------------------
            -- FINAL ELIGIBLE RECORDS
            -- --------------------------------------

            COUNT(*) FILTER (
                WHERE
                    LCLid IS NOT NULL
                    AND household_value <> ''

                    AND parsed_timestamp >=
                        MAKE_TIMESTAMP(?, 1, 1, 0, 0, 0)

                    AND parsed_timestamp <
                        MAKE_TIMESTAMP(? + 1, 1, 1, 0, 0, 0)

                    AND parsed_energy IS NOT NULL
                    AND parsed_energy >= 0
            ) AS eligible_rows,

            -- --------------------------------------
            -- MUTUALLY EXCLUSIVE EXCLUSION REASONS
            -- Every excluded row belongs to one category.
            -- --------------------------------------

            -- Priority 1: Missing household identifier

            COUNT(*) FILTER (
                WHERE
                    LCLid IS NULL
                    OR household_value = ''
            ) AS excluded_missing_household_ids,

            -- Priority 2: Missing timestamp

            COUNT(*) FILTER (
                WHERE
                    LCLid IS NOT NULL
                    AND household_value <> ''

                    AND (
                        tstp IS NULL
                        OR timestamp_value = ''
                    )
            ) AS excluded_missing_timestamps,

            -- Priority 3: Invalid timestamp

            COUNT(*) FILTER (
                WHERE
                    LCLid IS NOT NULL
                    AND household_value <> ''

                    AND tstp IS NOT NULL
                    AND timestamp_value <> ''

                    AND parsed_timestamp IS NULL
            ) AS excluded_invalid_timestamps,

            -- Priority 4: Timestamp outside selected year

            COUNT(*) FILTER (
                WHERE
                    LCLid IS NOT NULL
                    AND household_value <> ''

                    AND parsed_timestamp IS NOT NULL

                    AND (
                        parsed_timestamp <
                            MAKE_TIMESTAMP(?, 1, 1, 0, 0, 0)

                        OR parsed_timestamp >=
                            MAKE_TIMESTAMP(? + 1, 1, 1, 0, 0, 0)
                    )
            ) AS excluded_outside_selected_year,

            -- Priority 5: Missing energy value
            -- Only records with valid selected-year timestamps.

            COUNT(*) FILTER (
                WHERE
                    LCLid IS NOT NULL
                    AND household_value <> ''

                    AND parsed_timestamp >=
                        MAKE_TIMESTAMP(?, 1, 1, 0, 0, 0)

                    AND parsed_timestamp <
                        MAKE_TIMESTAMP(? + 1, 1, 1, 0, 0, 0)

                    AND (
                        "energy(kWh/hh)" IS NULL
                        OR energy_value = ''
                    )
            ) AS excluded_missing_energy_values,

            -- Priority 6: Invalid energy value

            COUNT(*) FILTER (
                WHERE
                    LCLid IS NOT NULL
                    AND household_value <> ''

                    AND parsed_timestamp >=
                        MAKE_TIMESTAMP(?, 1, 1, 0, 0, 0)

                    AND parsed_timestamp <
                        MAKE_TIMESTAMP(? + 1, 1, 1, 0, 0, 0)

                    AND "energy(kWh/hh)" IS NOT NULL
                    AND energy_value <> ''

                    AND parsed_energy IS NULL
            ) AS excluded_invalid_energy_values,

            -- Priority 7: Negative energy value

            COUNT(*) FILTER (
                WHERE
                    LCLid IS NOT NULL
                    AND household_value <> ''

                    AND parsed_timestamp >=
                        MAKE_TIMESTAMP(?, 1, 1, 0, 0, 0)

                    AND parsed_timestamp <
                        MAKE_TIMESTAMP(? + 1, 1, 1, 0, 0, 0)

                    AND parsed_energy < 0
            ) AS excluded_negative_energy_values

        FROM classified

    """, [
        selected_year,

        selected_year,
        selected_year,

        selected_year,
        selected_year,

        selected_year,
        selected_year,

        selected_year,
        selected_year,

        selected_year,
        selected_year
    ]).fetchdf().iloc[0].to_dict()

    print("Raw data quality counts collected.")

    # ----------------------------------------------
    # EXACT DUPLICATE AUDIT
    # ----------------------------------------------

    print("\nChecking exact duplicate records...")
    print("This step may take additional time on the full dataset.")

    duplicate_result = connection.execute("""
        SELECT COALESCE(SUM(record_count - 1), 0)

        FROM (
            SELECT
                COUNT(*) AS record_count

            FROM raw_readings

            WHERE LCLid IS NOT NULL
              AND TRIM(CAST(LCLid AS VARCHAR)) <> ''

              AND TRY_CAST(tstp AS TIMESTAMP) >=
                  MAKE_TIMESTAMP(?, 1, 1, 0, 0, 0)

              AND TRY_CAST(tstp AS TIMESTAMP) <
                  MAKE_TIMESTAMP(? + 1, 1, 1, 0, 0, 0)

              AND TRY_CAST("energy(kWh/hh)" AS DOUBLE) IS NOT NULL

              AND TRY_CAST("energy(kWh/hh)" AS DOUBLE) >= 0

            GROUP BY
                LCLid,
                tstp,
                "energy(kWh/hh)"

            HAVING COUNT(*) > 1
        )
    """, [
        selected_year,
        selected_year
    ]).fetchone()

    audit["duplicate_rows"] = int(
        duplicate_result[0] or 0
    )

    # ----------------------------------------------
    # CONVERT AUDIT RESULTS TO INTEGERS
    # ----------------------------------------------

    for key in audit:
        audit[key] = int(audit[key] or 0)

    # ----------------------------------------------
    # TOTAL EXCLUDED RECORDS
    # ----------------------------------------------

    audit["excluded_rows"] = (
        audit["raw_rows_read"] -
        audit["eligible_rows"]
    )

    # ----------------------------------------------
    # MUTUALLY EXCLUSIVE EXCLUSION TOTAL
    # ----------------------------------------------

    exclusion_categories = [
        "excluded_missing_household_ids",
        "excluded_missing_timestamps",
        "excluded_invalid_timestamps",
        "excluded_outside_selected_year",
        "excluded_missing_energy_values",
        "excluded_invalid_energy_values",
        "excluded_negative_energy_values"
    ]

    audit["exclusion_category_total"] = sum(
        audit[key]
        for key in exclusion_categories
    )

    # ----------------------------------------------
    # AUDIT RECONCILIATION CHECK
    # ----------------------------------------------

    if (
        audit["exclusion_category_total"]
        != audit["excluded_rows"]
    ):
        raise ValueError(
            "Cleaning audit reconciliation failed. "
            f"Categorized exclusions: "
            f"{audit['exclusion_category_total']:,}; "
            f"total exclusions: "
            f"{audit['excluded_rows']:,}."
        )

    audit["audit_reconciled"] = 1

    print("\nCleaning audit reconciled successfully.")

    print(
        f"Raw rows read: {audit['raw_rows_read']:,}"
    )

    print(
        f"Eligible records: {audit['eligible_rows']:,}"
    )

    print(
        f"Excluded records: {audit['excluded_rows']:,}"
    )

    print(
        f"Categorized exclusions: "
        f"{audit['exclusion_category_total']:,}"
    )

    print(
        f"Extra duplicate rows: "
        f"{audit['duplicate_rows']:,}"
    )

    return audit


# ==================================================
# 4. DATASET INFORMATION AND PREVIEW
# ==================================================

def collect_dataset_information(
    connection,
    file_count,
    selected_year,
    results
):
    """Collect retained-data information and cleaning audit."""

    print("\nCollecting dataset information...")

    audit = calculate_cleaning_audit(
        connection,
        selected_year
    )

    retained = connection.execute("""
        SELECT
            COUNT(*) AS valid_readings,

            COUNT(DISTINCT household_id)
                AS households,

            COUNT(DISTINCT CAST(timestamp AS DATE))
                AS dates_covered

        FROM cleaned_readings
    """).fetchdf().iloc[0].to_dict()

    preview = connection.execute("""
        SELECT
            household_id,
            timestamp,
            energy_kwh_hh

        FROM cleaned_readings

        ORDER BY
            timestamp,
            household_id

        LIMIT 10
    """).fetchdf()

    dataset_info = {}

    dataset_info.update(audit)
    dataset_info.update(retained)

    dataset_info["csv_files_processed"] = int(file_count)

    dataset_info["selected_year"] = int(selected_year)

    dataset_info["daily_records"] = int(
        len(results["daily_consumption"])
    )

    dataset_info["duplicate_status"] = (
        f"{dataset_info['duplicate_rows']:,} extra duplicate "
        "rows identified among otherwise valid selected-year "
        "records. Duplicate rows have not been removed."
    )

    dataset_info["filter_rules"] = [
        f"Timestamp must fall within {selected_year}.",
        "Timestamp must be valid.",
        "Household identifier must not be missing or blank.",
        "Energy reading must be numeric.",
        "Energy reading must be nonnegative."
    ]

    dataset_info["cleaning_note"] = (
        "Raw data-quality indicators may overlap because one "
        "record can contain multiple quality issues. The "
        "exclusion breakdown assigns each excluded record one "
        "primary reason, making the categories mutually "
        "exclusive. Malformed CSV rows skipped by the CSV reader "
        "may not appear in the audit. Duplicate records are "
        "counted separately and are not automatically removed."
    )

    return dataset_info, preview


# ==================================================
# 5. DAILY CONSUMPTION
# ==================================================

def calculate_daily_consumption(connection):
    """
    Calculate total daily consumption and peak
    half-hourly reading for each household.
    """

    return connection.execute("""
        SELECT
            household_id,

            CAST(timestamp AS DATE) AS date,

            SUM(energy_kwh_hh)
                AS daily_consumption_kwh,

            MAX(energy_kwh_hh)
                AS daily_peak_kwh_hh

        FROM cleaned_readings

        GROUP BY
            household_id,
            CAST(timestamp AS DATE)

        ORDER BY
            date,
            household_id
    """).fetchdf()


# ==================================================
# 6. WEEKDAY AND WEEKEND COMPARISON
# ==================================================

def compare_day_types(connection):
    """Compare electricity consumption by day type."""

    return connection.execute("""
        SELECT
            CASE
                WHEN DAYOFWEEK(timestamp) IN (0, 6)
                THEN 'Weekend'
                ELSE 'Weekday'
            END AS day_type,

            COUNT(*) AS count,

            AVG(energy_kwh_hh) AS mean,

            MEDIAN(energy_kwh_hh) AS median,

            STDDEV_POP(energy_kwh_hh)
                AS standard_deviation

        FROM cleaned_readings

        GROUP BY day_type

        ORDER BY day_type
    """).fetchdf()


# ==================================================
# 7. HOURLY CONSUMPTION PROFILE
# ==================================================

def calculate_hourly_profile(connection):
    """Calculate average consumption for each clock hour."""

    return connection.execute("""
        SELECT
            HOUR(timestamp) AS hour,

            AVG(energy_kwh_hh)
                AS average_energy_kwh_hh

        FROM cleaned_readings

        GROUP BY hour

        ORDER BY hour
    """).fetchdf()


# ==================================================
# 8. MONTHLY CONSUMPTION PROFILE
# ==================================================

def calculate_monthly_profile(connection):
    """Calculate monthly averages using all valid readings."""

    return connection.execute("""
        SELECT
            STRFTIME(timestamp, '%Y-%m') AS month,

            AVG(energy_kwh_hh)
                AS average_energy_kwh_hh,

            COUNT(*) AS reading_count

        FROM cleaned_readings

        GROUP BY month

        ORDER BY month
    """).fetchdf()


# ==================================================
# 9. FULL-DATASET INTERVAL STATISTICS
# ==================================================

def calculate_interval_statistics(connection):
    """
    Calculate full-dataset statistics and IQR outliers.

    Standard deviation and variance use population formulas.
    """

    result = connection.execute("""
        WITH quartiles AS (
            SELECT
                QUANTILE_CONT(
                    energy_kwh_hh,
                    0.25
                ) AS q1,

                QUANTILE_CONT(
                    energy_kwh_hh,
                    0.75
                ) AS q3

            FROM cleaned_readings
        )

        SELECT
            COUNT(*) AS count,

            AVG(energy_kwh_hh) AS mean,

            MEDIAN(energy_kwh_hh) AS median,

            STDDEV_POP(energy_kwh_hh)
                AS standard_deviation,

            VAR_POP(energy_kwh_hh)
                AS variance,

            MIN(energy_kwh_hh) AS minimum,

            MAX(energy_kwh_hh) AS maximum,

            SKEWNESS(energy_kwh_hh) AS skewness,

            quartiles.q1,

            quartiles.q3,

            quartiles.q3 - quartiles.q1 AS iqr,

            SUM(
                CASE
                    WHEN energy_kwh_hh <
                        quartiles.q1 -
                        1.5 * (quartiles.q3 - quartiles.q1)

                    OR energy_kwh_hh >
                        quartiles.q3 +
                        1.5 * (quartiles.q3 - quartiles.q1)

                    THEN 1
                    ELSE 0
                END
            ) AS outlier_count

        FROM cleaned_readings

        CROSS JOIN quartiles

        GROUP BY
            quartiles.q1,
            quartiles.q3
    """).fetchdf()

    if result.empty:
        raise ValueError(
            "No valid readings were found for interval statistics."
        )

    return result.iloc[0].to_dict()


# ==================================================
# 10. COMPLETE DATA ANALYSIS
# ==================================================

def analyze_data(connection):
    """
    Run all statistical calculations and return
    full-dataset summaries for the dashboard.
    """

    print("Calculating interval statistics...")

    interval_statistics = (
        calculate_interval_statistics(connection)
    )

    print("Calculating daily household consumption...")

    daily = calculate_daily_consumption(connection)

    daily_statistics = calculate_statistics(
        daily["daily_consumption_kwh"]
    )

    peak_statistics = calculate_statistics(
        daily["daily_peak_kwh_hh"]
    )

    print("Comparing weekdays and weekends...")

    comparison = compare_day_types(connection)

    print("Calculating hourly consumption profile...")

    hourly = calculate_hourly_profile(connection)

    print("Calculating monthly consumption profile...")

    monthly = calculate_monthly_profile(connection)

    print("Calculating daily consumption correlation...")

    correlation = None

    if len(daily) >= 2:
        correlation_value = daily[
            "daily_consumption_kwh"
        ].corr(
            daily["daily_peak_kwh_hh"]
        )

        if pd.notna(correlation_value):
            correlation = float(correlation_value)

    return {
        "statistics": interval_statistics,
        "daily_statistics": daily_statistics,
        "peak_statistics": peak_statistics,
        "day_comparison": comparison,
        "daily_consumption": daily,
        "hourly_profile": hourly,
        "monthly_profile": monthly,
        "correlation": correlation
    }


# ==================================================
# 11. REPRESENTATIVE VISUALIZATION SAMPLE
# ==================================================

def create_visualization_sample(connection):
    """
    Create a reproducible representative sample
    for the histogram and boxplot.
    """

    return connection.execute(f"""
        SELECT
            household_id,

            timestamp,

            energy_kwh_hh,

            HOUR(timestamp) AS hour,

            CAST(timestamp AS DATE) AS date,

            YEAR(timestamp) AS year,

            CASE
                WHEN DAYOFWEEK(timestamp) IN (0, 6)
                THEN 'Weekend'
                ELSE 'Weekday'
            END AS day_type

        FROM cleaned_readings

        USING SAMPLE reservoir({SAMPLE_SIZE} ROWS)

        REPEATABLE (42)
    """).fetchdf()


# ==================================================
# 12. COMPLETE DATASET PROCESSING
# ==================================================

def process_dataset(max_files=None, selected_year=2013):
    """
    Process selected CSV files, calculate statistics,
    audit data quality, and create a visualization sample.
    """

    connection, file_count = load_data(
        max_files=max_files,
        selected_year=selected_year
    )

    try:
        print(f"\nFILES PROCESSED: {file_count}")

        print(f"SELECTED YEAR: {selected_year}")

        print("\nRunning full-dataset analysis...")

        results = analyze_data(connection)

        dataset_info, preview = collect_dataset_information(
            connection,
            file_count,
            selected_year,
            results
        )

        results["dataset_info"] = dataset_info

        results["cleaned_preview"] = preview

        print("\nCreating visualization sample...")

        sample = create_visualization_sample(connection)

        print(
            f"VISUALIZATION SAMPLE ROWS: {len(sample):,}"
        )

        print("\nDATA CLEANING AUDIT")
        print("-------------------")

        print(
            f"Raw rows read: "
            f"{dataset_info['raw_rows_read']:,}"
        )

        print(
            f"Missing household IDs: "
            f"{dataset_info['missing_household_ids']:,}"
        )

        print(
            f"Missing timestamps: "
            f"{dataset_info['missing_timestamps']:,}"
        )

        print(
            f"Invalid timestamps: "
            f"{dataset_info['invalid_timestamps']:,}"
        )

        print(
            f"Missing energy values: "
            f"{dataset_info['missing_energy_values']:,}"
        )

        print(
            f"Invalid energy values: "
            f"{dataset_info['invalid_energy_values']:,}"
        )

        print(
            f"Negative energy values: "
            f"{dataset_info['negative_energy_values']:,}"
        )

        print(
            f"Outside selected year: "
            f"{dataset_info['outside_selected_year']:,}"
        )

        print(
            f"Successfully parsed energy values: "
            f"{dataset_info['successfully_parsed_energy_values']:,}"
        )

        print(
            f"Eligible records: "
            f"{dataset_info['eligible_rows']:,}"
        )

        print("\nEXCLUSIVE EXCLUSION BREAKDOWN")

        print(
            f"Missing household IDs: "
            f"{dataset_info['excluded_missing_household_ids']:,}"
        )

        print(
            f"Missing timestamps: "
            f"{dataset_info['excluded_missing_timestamps']:,}"
        )

        print(
            f"Invalid timestamps: "
            f"{dataset_info['excluded_invalid_timestamps']:,}"
        )

        print(
            f"Outside selected year: "
            f"{dataset_info['excluded_outside_selected_year']:,}"
        )

        print(
            f"Missing energy values: "
            f"{dataset_info['excluded_missing_energy_values']:,}"
        )

        print(
            f"Invalid energy values: "
            f"{dataset_info['excluded_invalid_energy_values']:,}"
        )

        print(
            f"Negative energy values: "
            f"{dataset_info['excluded_negative_energy_values']:,}"
        )

        print(
            f"Total excluded records: "
            f"{dataset_info['excluded_rows']:,}"
        )

        print(
            f"Categorized exclusions: "
            f"{dataset_info['exclusion_category_total']:,}"
        )

        print(
            f"Extra duplicate rows: "
            f"{dataset_info['duplicate_rows']:,}"
        )

        print(
            f"Final retained readings: "
            f"{dataset_info['valid_readings']:,}"
        )

        print(
            f"Unique households: "
            f"{dataset_info['households']:,}"
        )

        print(
            f"Dates represented: "
            f"{dataset_info['dates_covered']:,}"
        )

        print("\nAUDIT STATUS: RECONCILED")

        print("\nAnalysis completed successfully.")

        return sample, results

    finally:
        connection.close()
