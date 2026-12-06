
from pathlib import Path
import glob

import numpy as np
import pandas as pd


DATA_FOLDER = Path("data/halfhourly_dataset")
CHUNK_SIZE = 100_000


def load_data(max_files=None):
    """Load CSV files in chunks to limit memory usage."""
    files = sorted(glob.glob(str(DATA_FOLDER / "*.csv")))

    if max_files is not None:
        files = files[:max_files]

    if not files:
        raise FileNotFoundError(f"No CSV files found in {DATA_FOLDER}")

    for file in files:
        for chunk in pd.read_csv(file, chunksize=CHUNK_SIZE):
            yield chunk


def clean_data(data):
    """Clean and prepare smart meter readings."""
    data = data.copy()

    required = ["LCLid", "tstp", "energy(kWh/hh)"]
    missing = [column for column in required if column not in data.columns]

    if missing:
        raise ValueError(f"Missing dataset columns: {missing}")

    data = data.rename(columns={
        "LCLid": "household_id",
        "tstp": "timestamp",
        "energy(kWh/hh)": "energy_kwh_hh"
    })

    data["timestamp"] = pd.to_datetime(data["timestamp"], errors="coerce")
    data["energy_kwh_hh"] = pd.to_numeric(
        data["energy_kwh_hh"], errors="coerce"
    )

    data = data.dropna(
        subset=["household_id", "timestamp", "energy_kwh_hh"]
    )

    data = data[data["energy_kwh_hh"] >= 0].copy()

    data["hour"] = data["timestamp"].dt.hour
    data["date"] = data["timestamp"].dt.date
    data["year"] = data["timestamp"].dt.year
    data["day_type"] = np.where(
        data["timestamp"].dt.dayofweek >= 5,
        "Weekend",
        "Weekday"
    )

    return data


def calculate_statistics(series):
    """Calculate descriptive statistics and IQR outliers."""
    series = pd.to_numeric(series, errors="coerce").dropna()

    if series.empty:
        return {}

    q1 = series.quantile(0.25)
    q3 = series.quantile(0.75)
    iqr = q3 - q1

    return {
        "count": int(series.count()),
        "mean": float(np.mean(series)),
        "median": float(np.median(series)),
        "standard_deviation": float(np.std(series)),
        "variance": float(np.var(series)),
        "minimum": float(series.min()),
        "maximum": float(series.max()),
        "skewness": float(series.skew()),
        "q1": float(q1),
        "q3": float(q3),
        "iqr": float(iqr),
        "outlier_count": int(
            ((series < q1 - 1.5 * iqr) |
             (series > q3 + 1.5 * iqr)).sum()
        )
    }


def compare_day_types(data):
    """Compare weekday and weekend half-hour readings."""
    return data.groupby("day_type")["energy_kwh_hh"].agg(
        count="count",
        mean="mean",
        median="median",
        standard_deviation="std"
    ).reset_index()


def calculate_daily_consumption(data):
    """Calculate total daily consumption per household."""
    daily = data.groupby(
        ["household_id", "date"]
    )["energy_kwh_hh"].sum().reset_index()

    return daily.rename(
        columns={"energy_kwh_hh": "daily_consumption_kwh"}
    )


def calculate_hourly_profile(data):
    """Calculate average half-hour consumption by clock hour."""
    return data.groupby("hour")["energy_kwh_hh"].mean().reset_index(
        name="average_energy_kwh_hh"
    )


def calculate_daily_peak(data):
    """Calculate each household's highest half-hour reading per day."""
    return data.groupby(
        ["household_id", "date"]
    )["energy_kwh_hh"].max().reset_index(
        name="daily_peak_kwh_hh"
    )


def calculate_correlation(daily):
    """Calculate correlation between daily total and daily peak."""
    if daily.empty or len(daily) < 2:
        return None

    return float(
        daily["daily_consumption_kwh"].corr(
            daily["daily_peak_kwh_hh"]
        )
    )


def analyze_data(data):
    """Run statistical analyses on a prepared DataFrame."""
    daily = calculate_daily_consumption(data)
    peak = calculate_daily_peak(data)

    daily = daily.merge(
        peak,
        on=["household_id", "date"],
        how="inner"
    )

    return {
        "statistics": calculate_statistics(data["energy_kwh_hh"]),
        "daily_statistics": calculate_statistics(
            daily["daily_consumption_kwh"]
        ),
        "peak_statistics": calculate_statistics(
            daily["daily_peak_kwh_hh"]
        ),
        "day_comparison": compare_day_types(data),
        "daily_consumption": daily,
        "hourly_profile": calculate_hourly_profile(data),
        "correlation": calculate_correlation(daily)
    }


def process_dataset(max_files=None, selected_year=2013):
    """Process files in chunks and retain only the selected year."""
    cleaned_chunks = []

    for chunk in load_data(max_files=max_files):
        cleaned = clean_data(chunk)
        cleaned = cleaned[cleaned["year"] == selected_year]

        if not cleaned.empty:
            cleaned_chunks.append(cleaned)

    if not cleaned_chunks:
        raise ValueError(
            f"No valid readings found for year {selected_year}."
        )

    data = pd.concat(cleaned_chunks, ignore_index=True)
    return data, analyze_data(data)
