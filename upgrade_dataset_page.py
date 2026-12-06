from pathlib import Path

path = Path("templates/dataset.html")
code = path.read_text(encoding="utf-8")

# Make existing dataset metrics dynamic.
replacements = {
    '<strong>112</strong>':
        '<strong>{{ dataset_info.csv_files_processed if dataset_info else 112 }}</strong>',
    '<strong>5,528</strong>':
        '<strong>{{ "{:,}".format(dataset_info.households) if dataset_info else "5,528" }}</strong>',
    '<strong>93.02M</strong>':
        '<strong>{{ "{:,.2f}".format(dataset_info.valid_readings / 1000000) ~ "M" if dataset_info else "93.02M" }}</strong>',
    '<strong>1.94M</strong>':
        '<strong>{{ "{:,.2f}".format(dataset_info.daily_records / 1000000) ~ "M" if dataset_info else "1.94M" }}</strong>',
    '<strong>2013</strong>':
        '<strong>{{ selected_year }}</strong>'
}

for old, new in replacements.items():
    if old not in code:
        print("NOTICE: Metric not found:", old)
    else:
        code = code.replace(old, new, 1)

styles = """
    .live-report {
        background: #fffafc;
        border: 1px solid #f0e3eb;
        border-radius: 18px;
        padding: 23px;
        margin-bottom: 20px;
    }

    .live-report h3 {
        color: #59475b;
        margin: 0 0 14px;
        font-size: 16px;
    }

    .report-grid {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 12px;
    }

    .report-item {
        background: white;
        border: 1px solid #f0e7eb;
        border-radius: 12px;
        padding: 14px;
        color: #796d7d;
        font-size: 13px;
    }

    .report-item strong {
        display: block;
        color: #59475b;
        font-size: 19px;
        margin-top: 5px;
    }

    .preview-table {
        width: 100%;
        border-collapse: collapse;
        min-width: 480px;
    }

    .preview-table th,
    .preview-table td {
        padding: 11px;
        text-align: left;
        border-bottom: 1px solid #f0e7eb;
        font-size: 12px;
    }

    .preview-table th {
        background: #fff0f3;
        color: #875d76;
    }

    @media (max-width: 550px) {
        .report-grid {
            grid-template-columns: 1fr;
        }
    }
"""

if ".live-report {" not in code:
    code = code.replace(
        "    @keyframes twinkle {",
        styles + "\n    @keyframes twinkle {",
        1
    )

report = """
    {% if dataset_info %}
    <section class="dataset-section">
        <div class="section-heading">
            <span class="section-icon">⚙</span>
            <h2>Live Data Processing Report</h2>
        </div>

        <p>
            These values are retrieved from the research pipeline
            using the selected dataset and year.
        </p>

        <div class="live-report">
            <h3>✦ Processing Summary</h3>
            <div class="report-grid">
                <div class="report-item">
                    CSV files processed
                    <strong>{{ dataset_info.csv_files_processed }}</strong>
                </div>
                <div class="report-item">
                    Valid readings
                    <strong>{{ "{:,}".format(dataset_info.valid_readings) }}</strong>
                </div>
                <div class="report-item">
                    Unique households
                    <strong>{{ "{:,}".format(dataset_info.households) }}</strong>
                </div>
                <div class="report-item">
                    Daily household records
                    <strong>{{ "{:,}".format(dataset_info.daily_records) }}</strong>
                </div>
                <div class="report-item">
                    Dates represented
                    <strong>{{ dataset_info.dates_covered }}</strong>
                </div>
                <div class="report-item">
                    Missing household identifiers in retained records
                    <strong>{{ dataset_info.missing_household_ids }}</strong>
                </div>
            </div>
        </div>

        <h3>Filtering rules applied</h3>
        <ul class="dataset-list">
            {% for rule in dataset_info.filter_rules %}
                <li>{{ rule }}</li>
            {% endfor %}
        </ul>

        <div class="dataset-note">
            <strong>Duplicate records:</strong>
            {{ dataset_info.duplicate_status }}
            <br>
            <strong>Cleaning note:</strong>
            Invalid timestamps and invalid, missing, or negative
            energy readings are excluded by the pipeline.
            A separate count of each exclusion category has not
            yet been calculated.
        </div>
    </section>

    <section class="dataset-section">
        <div class="section-heading">
            <span class="section-icon">▤</span>
            <h2>Cleaned Data Preview</h2>
        </div>

        <p>
            The following are actual records retrieved from the
            cleaned dataset.
        </p>

        <div class="dataset-table-wrap">
            <table class="preview-table">
                <thead>
                    <tr>
                        <th>Household ID</th>
                        <th>Timestamp</th>
                        <th>Energy (kWh/half-hour)</th>
                    </tr>
                </thead>
                <tbody>
                    {% for item in cleaned_preview %}
                    <tr>
                        <td>{{ item.household_id }}</td>
                        <td>{{ item.timestamp }}</td>
                        <td>{{ "%.4f"|format(item.energy_kwh_hh) }}</td>
                    </tr>
                    {% else %}
                    <tr>
                        <td colspan="3">No preview records available.</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
    </section>
    {% else %}
    <section class="dataset-section">
        <h2>Dataset processing information unavailable</h2>
        <p>Open the Dashboard first and check the terminal for processing errors.</p>
    </section>
    {% endif %}

"""

marker = '    <div class="research-significance">'

if marker not in code:
    raise SystemExit("Could not find insertion point. No changes made.")

if "Live Data Processing Report" not in code:
    code = code.replace(marker, report + marker, 1)

path.write_text(code, encoding="utf-8")
print("SUCCESS: Dataset page upgraded.")
