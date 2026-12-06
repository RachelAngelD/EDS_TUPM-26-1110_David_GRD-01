
from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt
import plotly.graph_objects as go


# --------------------------------------------------
# OUTPUT DIRECTORIES
# --------------------------------------------------

STATIC_FOLDER = Path("outputs/static")
ANIMATION_FOLDER = Path("outputs/animations")


def prepare_output_folders():
    """Create folders for generated graphs and animations."""

    STATIC_FOLDER.mkdir(parents=True, exist_ok=True)
    ANIMATION_FOLDER.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------
# STATIC GRAPH 1: CONSUMPTION DISTRIBUTION
# --------------------------------------------------

def create_consumption_distribution(data):
    """Display the distribution of half-hourly consumption."""

    plt.figure(figsize=(9, 5))

    plt.hist(
        data["energy_kwh_hh"].dropna(),
        bins=50,
        edgecolor="black"
    )

    plt.title(
        "Distribution of Half-Hour Electricity Consumption"
    )
    plt.xlabel("Electricity Consumption (kWh per half-hour)")
    plt.ylabel("Frequency")

    plt.tight_layout()

    plt.savefig(
        STATIC_FOLDER / "consumption_distribution.png",
        dpi=300
    )

    plt.close()


# --------------------------------------------------
# STATIC GRAPH 2: WEEKDAY VS WEEKEND
# --------------------------------------------------

def create_day_comparison(data):
    """Compare weekday and weekend consumption."""

    weekday = data.loc[
        data["day_type"] == "Weekday",
        "energy_kwh_hh"
    ].dropna()

    weekend = data.loc[
        data["day_type"] == "Weekend",
        "energy_kwh_hh"
    ].dropna()

    plt.figure(figsize=(8, 5))

    plt.boxplot(
        [weekday, weekend],
        tick_labels=["Weekday", "Weekend"]
    )

    plt.title(
        "Weekday and Weekend Consumption Comparison"
    )
    plt.xlabel("Day Type")
    plt.ylabel("Electricity Consumption (kWh per half-hour)")

    plt.tight_layout()

    plt.savefig(
        STATIC_FOLDER / "weekday_weekend_comparison.png",
        dpi=300
    )

    plt.close()


# --------------------------------------------------
# STATIC GRAPH 3: HOURLY CONSUMPTION PROFILE
# --------------------------------------------------

def create_hourly_profile(results):
    """Display average hourly consumption from all readings."""

    hourly = results["hourly_profile"].sort_values("hour")

    plt.figure(figsize=(9, 5))

    plt.plot(
        hourly["hour"],
        hourly["average_energy_kwh_hh"],
        marker="o"
    )

    plt.title(
        "Average Electricity Consumption by Hour"
    )
    plt.xlabel("Hour of Day")
    plt.ylabel("Average Consumption (kWh per half-hour)")

    plt.xticks(range(24))
    plt.grid(True)

    plt.tight_layout()

    plt.savefig(
        STATIC_FOLDER / "hourly_consumption_profile.png",
        dpi=300
    )

    plt.close()


# --------------------------------------------------
# ANIMATION 1: MONTHLY CONSUMPTION
# --------------------------------------------------

def create_monthly_animation(results):
    """Animate monthly average consumption across the full dataset."""

    monthly = results["monthly_profile"].copy()

    months = monthly["month"].tolist()

    values = monthly[
        "average_energy_kwh_hh"
    ].tolist()

    frames = []

    for i in range(len(months)):

        frames.append(
            go.Frame(
                data=[
                    go.Bar(
                        x=months[:i + 1],
                        y=values[:i + 1],
                        name="Average Consumption"
                    )
                ],
                name=str(i)
            )
        )

    fig = go.Figure(
        data=[
            go.Bar(
                x=months[:1],
                y=values[:1]
            )
        ],
        frames=frames
    )

    fig.update_layout(
        title="Monthly Average Electricity Consumption",
        xaxis_title="Month",
        yaxis_title="Average Consumption (kWh per half-hour)",
        xaxis={
            "categoryorder": "array",
            "categoryarray": months
        },
        updatemenus=[
            {
                "type": "buttons",
                "showactive": True,
                "buttons": [
                    {
                        "label": "Play",
                        "method": "animate",
                        "args": [
                            None,
                            {
                                "frame": {
                                    "duration": 500,
                                    "redraw": True
                                },
                                "fromcurrent": True
                            }
                        ]
                    },
                    {
                        "label": "Pause",
                        "method": "animate",
                        "args": [
                            [None],
                            {
                                "mode": "immediate",
                                "frame": {
                                    "duration": 0,
                                    "redraw": False
                                }
                            }
                        ]
                    }
                ]
            }
        ]
    )

    fig.write_html(
        ANIMATION_FOLDER / "monthly_consumption_animation.html"
    )


# --------------------------------------------------
# ANIMATION 2: HOUSEHOLD CONSUMPTION
# --------------------------------------------------

def create_household_animation(results):
    """Animate daily consumption for five selected households."""

    daily = results["daily_consumption"].copy()

    # Identify five households with the highest average
    # daily consumption in the selected year.

    household_means = (
        daily.groupby("household_id")["daily_consumption_kwh"]
        .mean()
        .sort_values(ascending=False)
    )

    selected_households = household_means.head(5).index.tolist()

    daily = daily[
        daily["household_id"].isin(selected_households)
    ].copy()

    daily["date"] = pd.to_datetime(daily["date"])

    # Organize daily consumption by date and household.

    pivot = daily.pivot(
        index="date",
        columns="household_id",
        values="daily_consumption_kwh"
    )

    pivot = pivot.reindex(
        columns=selected_households
    ).fillna(0)

    dates = [
        date.strftime("%Y-%m-%d")
        for date in pivot.index
    ]

    frames = []

    for i, date in enumerate(dates):

        frames.append(
            go.Frame(
                data=[
                    go.Bar(
                        x=selected_households,
                        y=pivot.iloc[i].tolist()
                    )
                ],
                name=date
            )
        )

    fig = go.Figure(
        data=[
            go.Bar(
                x=selected_households,
                y=pivot.iloc[0].tolist()
            )
        ],
        frames=frames
    )

    fig.update_layout(
        title="Daily Electricity Consumption of Five Households",
        xaxis_title="Household",
        yaxis_title="Daily Consumption (kWh)",
        updatemenus=[
            {
                "type": "buttons",
                "showactive": True,
                "buttons": [
                    {
                        "label": "Play",
                        "method": "animate",
                        "args": [
                            None,
                            {
                                "frame": {
                                    "duration": 150,
                                    "redraw": True
                                },
                                "fromcurrent": True
                            }
                        ]
                    },
                    {
                        "label": "Pause",
                        "method": "animate",
                        "args": [
                            [None],
                            {
                                "mode": "immediate",
                                "frame": {
                                    "duration": 0,
                                    "redraw": False
                                }
                            }
                        ]
                    }
                ]
            }
        ],
        sliders=[
            {
                "steps": [
                    {
                        "method": "animate",
                        "label": date,
                        "args": [
                            [date],
                            {
                                "mode": "immediate",
                                "frame": {
                                    "duration": 0,
                                    "redraw": True
                                }
                            }
                        ]
                    }
                    for date in dates
                ]
            }
        ]
    )

    fig.write_html(
        ANIMATION_FOLDER / "household_consumption_animation.html"
    )


# --------------------------------------------------
# GENERATE ALL VISUALIZATIONS
# --------------------------------------------------

def generate_all_visualizations(data, results):
    """Generate three static graphs and two animations."""

    prepare_output_folders()

    create_consumption_distribution(data)

    create_day_comparison(data)

    create_hourly_profile(results)

    create_monthly_animation(results)

    create_household_animation(results)

    print("\nVISUALIZATION GENERATION COMPLETE")
    print("Static graphs: 3")
    print("Playable animations: 2")
    print("Output folders:")
    print(STATIC_FOLDER.resolve())
    print(ANIMATION_FOLDER.resolve())
