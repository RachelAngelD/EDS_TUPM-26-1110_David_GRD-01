from pathlib import Path

path = Path("analysis/data_pipeline.py")
code = path.read_text(encoding="utf-8")

old = '''        results = analyze_data(connection)

        print("\\nCreating visualization sample...")

        sample = create_visualization_sample(
            connection
        )
'''

new = '''        results = analyze_data(connection)

        print("\\nCollecting dataset information...")

        dataset_info = connection.execute("""
            SELECT
                COUNT(*) AS valid_readings,
                COUNT(DISTINCT household_id) AS households,
                COUNT(DISTINCT CAST(timestamp AS DATE))
                    AS dates_covered,
                SUM(CASE WHEN household_id IS NULL
                    THEN 1 ELSE 0 END) AS missing_household_ids
            FROM cleaned_readings
        """).fetchdf().iloc[0].to_dict()

        preview = connection.execute("""
            SELECT
                household_id,
                timestamp,
                energy_kwh_hh
            FROM cleaned_readings
            ORDER BY timestamp, household_id
            LIMIT 10
        """).fetchdf()

        dataset_info["csv_files_processed"] = file_count
        dataset_info["selected_year"] = selected_year
        dataset_info["daily_records"] = len(
            results["daily_consumption"]
        )
        dataset_info["duplicate_status"] = (
            "Not assessed; no duplicate-removal step is currently applied."
        )
        dataset_info["filter_rules"] = [
            f"Timestamp is within {selected_year}.",
            "Timestamp must be valid.",
            "Energy reading must be numeric and nonnegative."
        ]

        results["dataset_info"] = dataset_info
        results["cleaned_preview"] = preview

        print("\\nCreating visualization sample...")

        sample = create_visualization_sample(
            connection
        )
'''

if old not in code:
    raise SystemExit("Could not find the expected pipeline section. No changes made.")

path.write_text(code.replace(old, new), encoding="utf-8")
print("SUCCESS: Pipeline updated.")
