
from pathlib import Path
import json
import logging

import pandas as pd


# ==========================================================
# CONFIGURATION
# ==========================================================

BASE_DIR = Path(__file__).resolve().parents[2]

INPUT_FILE = (
    BASE_DIR
    / "phase_01/data/processed/aligned/"
    / "colombo_food_price_climate_monthly.csv"
)

OUTPUT_DIR = (
    BASE_DIR
    / "phase_01/reports/time_series_suitability"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

SUMMARY_FILE = OUTPUT_DIR / "suitability_summary.json"
REPORT_FILE = OUTPUT_DIR / "suitability_report.md"
SERIES_FILE = OUTPUT_DIR / "commodity_series_suitability.csv"
SEGMENTS_FILE = OUTPUT_DIR / "continuous_price_segments.csv"
MISSINGNESS_FILE = OUTPUT_DIR / "monthly_missingness.csv"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger(__name__)


# ==========================================================
# SERIES DEFINITIONS
# ==========================================================

PRICE_SERIES = {
    "rice_fao_observed": {
        "commodity": "Rice FAO",
        "type": "Observed",
    },
    "rice_various_observed": {
        "commodity": "Rice Various",
        "type": "Observed",
    },
    "wheat_flour_observed": {
        "commodity": "Wheat Flour",
        "type": "Observed",
    },
    "rice_fao_closing_estimate": {
        "commodity": "Rice FAO",
        "type": "Closing Estimate",
    },
    "rice_various_closing_estimate": {
        "commodity": "Rice Various",
        "type": "Closing Estimate",
    },
    "wheat_flour_closing_estimate": {
        "commodity": "Wheat Flour",
        "type": "Closing Estimate",
    },
}

CLIMATE_COLUMNS = [
    "T2M",
    "T2M_MAX",
    "T2M_MIN",
    "PRECTOTCORR",
    "RH2M",
]


# ==========================================================
# LOAD DATA
# ==========================================================

def load_data():

    logger.info("Loading aligned dataset")

    if not INPUT_FILE.exists():
        raise FileNotFoundError(INPUT_FILE)

    df = pd.read_csv(INPUT_FILE)

    required = [
        "month",
        *PRICE_SERIES.keys(),
        *CLIMATE_COLUMNS,
        "date_coverage_ratio",
    ]

    missing = set(required) - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing required columns: {sorted(missing)}"
        )

    df["month"] = pd.to_datetime(
        df["month"],
        errors="raise",
    ).dt.to_period("M").dt.to_timestamp()

    df = df.sort_values("month").reset_index(drop=True)

    if df["month"].duplicated().any():
        raise ValueError("Duplicate monthly records detected")

    expected_months = pd.date_range(
        start=df["month"].min(),
        end=df["month"].max(),
        freq="MS",
    )

    if not df["month"].reset_index(drop=True).equals(
        pd.Series(expected_months, name="month")
    ):
        raise ValueError(
            "Monthly calendar is incomplete or irregular"
        )

    logger.info("Loaded %s monthly records", len(df))

    return df


# ==========================================================
# CONTINUOUS OBSERVED SEGMENTS
# ==========================================================

def find_continuous_segments(df, column):

    valid = df[column].notna()

    group_id = (~valid).cumsum()

    segments = []

    valid_rows = df.loc[valid].copy()

    if valid_rows.empty:
        return segments

    valid_rows["group_id"] = group_id[valid]

    for _, group in valid_rows.groupby("group_id"):

        segments.append({
            "column": column,
            "start_month": str(
                group["month"].min().date()
            ),
            "end_month": str(
                group["month"].max().date()
            ),
            "months": int(len(group)),
        })

    return segments


# ==========================================================
# LONGEST MISSING GAP
# ==========================================================

def longest_missing_gap(df, column):

    missing = df[column].isna()

    if not missing.any():
        return {
            "months": 0,
            "start_month": None,
            "end_month": None,
        }

    group_id = (~missing).cumsum()

    missing_rows = df.loc[missing].copy()
    missing_rows["group_id"] = group_id[missing]

    gaps = (
        missing_rows.groupby("group_id")
        .agg(
            start_month=("month", "min"),
            end_month=("month", "max"),
            months=("month", "count"),
        )
        .reset_index(drop=True)
    )

    longest = gaps.sort_values(
        ["months", "start_month"],
        ascending=[False, True],
    ).iloc[0]

    return {
        "months": int(longest["months"]),
        "start_month": str(
            longest["start_month"].date()
        ),
        "end_month": str(
            longest["end_month"].date()
        ),
    }


# ==========================================================
# SERIES ASSESSMENT
# ==========================================================

def assess_price_series(df):

    logger.info("Assessing commodity price series")

    results = []
    all_segments = []

    total_months = len(df)

    for column, metadata in PRICE_SERIES.items():

        valid_count = int(df[column].notna().sum())
        missing_count = int(df[column].isna().sum())

        coverage = (
            valid_count / total_months * 100
            if total_months
            else 0
        )

        segments = find_continuous_segments(
            df,
            column,
        )

        all_segments.extend(segments)

        longest_segment = max(
            [s["months"] for s in segments],
            default=0,
        )

        longest_gap = longest_missing_gap(
            df,
            column,
        )

        valid_dates = df.loc[
            df[column].notna(),
            "month",
        ]

        results.append({
            "column": column,
            "commodity": metadata["commodity"],
            "series_type": metadata["type"],
            "total_months": total_months,
            "available_records": valid_count,
            "missing_records": missing_count,
            "coverage_percent": round(coverage, 2),
            "longest_continuous_run_months": longest_segment,
            "number_of_continuous_segments": len(segments),
            "longest_missing_gap_months": longest_gap["months"],
            "longest_gap_start": longest_gap["start_month"],
            "longest_gap_end": longest_gap["end_month"],
            "first_available_month": (
                str(valid_dates.min().date())
                if not valid_dates.empty
                else None
            ),
            "last_available_month": (
                str(valid_dates.max().date())
                if not valid_dates.empty
                else None
            ),
        })

    return pd.DataFrame(results), pd.DataFrame(all_segments)


# ==========================================================
# MONTHLY MISSINGNESS
# ==========================================================

def build_monthly_missingness(df):

    result = df[["month"]].copy()

    for column in PRICE_SERIES:

        result[f"{column}_available"] = (
            df[column].notna()
        )

    return result


# ==========================================================
# CLIMATE ASSESSMENT
# ==========================================================

def assess_climate(df):

    results = []

    for column in CLIMATE_COLUMNS:

        valid = int(df[column].notna().sum())
        missing = int(df[column].isna().sum())

        results.append({
            "parameter": column,
            "available_months": valid,
            "missing_months": missing,
            "coverage_percent": round(
                valid / len(df) * 100, 2
            ),
        })

    return results


# ==========================================================
# REPORT GENERATION
# ==========================================================

def write_report(df, series_df, segments_df, climate):

    lines = [
        "# Commodity Time-Series Suitability Assessment",
        "",
        "## Assessment scope",
        "",
        "- Market: Colombo City",
        "- Frequency: Monthly",
        f"- Period: {df['month'].min().date()} to {df['month'].max().date()}",
        f"- Total calendar months: {len(df)}",
        "- Observed prices and closing estimates assessed separately",
        "- No missing price values were imputed",
        "",
        "## Commodity series assessment",
        "",
        "| Commodity | Series type | Available | Missing | Coverage | Longest continuous run | Longest gap |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]

    for _, row in series_df.iterrows():

        lines.append(
            f"| {row['commodity']} "
            f"| {row['series_type']} "
            f"| {row['available_records']} "
            f"| {row['missing_records']} "
            f"| {row['coverage_percent']}% "
            f"| {row['longest_continuous_run_months']} "
            f"| {row['longest_missing_gap_months']} |"
        )

    lines.extend([
        "",
        "## Climate completeness",
        "",
        "| Parameter | Available months | Missing months | Coverage |",
        "|---|---:|---:|---:|",
    ])

    for item in climate:

        lines.append(
            f"| {item['parameter']} "
            f"| {item['available_months']} "
            f"| {item['missing_months']} "
            f"| {item['coverage_percent']}% |"
        )

    lines.extend([
        "",
        "## Continuous observed-price periods",
        "",
    ])

    observed_segments = segments_df[
        segments_df["column"].isin([
            "rice_fao_observed",
            "rice_various_observed",
            "wheat_flour_observed",
        ])
    ] if not segments_df.empty else segments_df

    if observed_segments.empty:

        lines.append("No observed-price segments found.")

    else:

        for column in observed_segments["column"].unique():

            lines.append(f"### {column}")

            subset = observed_segments[
                observed_segments["column"] == column
            ].sort_values(
                "months",
                ascending=False,
            )

            for _, segment in subset.iterrows():

                lines.append(
                    f"- {segment['start_month']} to "
                    f"{segment['end_month']}: "
                    f"{segment['months']} months"
                )

            lines.append("")

    lines.extend([
        "## Methodological interpretation",
        "",
        "- Coverage percentage measures the proportion of months with available values.",
        "- A continuous run measures consecutive months with available values.",
        "- A long missing-data gap can affect time-series model training and validation.",
        "- Closing estimates are not treated as equivalent to directly observed prices.",
        "- Climate completeness does not guarantee that food prices are complete.",
        "- No commodity is automatically declared suitable or unsuitable by an arbitrary threshold.",
        "- Final model suitability requires temporal validation and sufficient usable observations.",
        "",
        "## Research limitations",
        "",
        "- This assessment covers Colombo City only.",
        "- NASA POWER climate variables are gridded/model-based estimates.",
        "- Missing observed food prices remain missing.",
        "- This report assesses data availability, not predictive relationships or causality.",
        "",
    ])

    REPORT_FILE.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )


# ==========================================================
# MAIN
# ==========================================================

def main():

    logger.info("Starting time-series suitability assessment")

    df = load_data()

    series_df, segments_df = assess_price_series(df)

    climate = assess_climate(df)

    missingness_df = build_monthly_missingness(df)

    summary = {
        "assessment": "Commodity Time-Series Suitability",
        "market": "Colombo City",
        "frequency": "Monthly",
        "total_months": int(len(df)),
        "start_month": str(df["month"].min().date()),
        "end_month": str(df["month"].max().date()),
        "commodity_series": series_df.to_dict(
            orient="records"
        ),
        "climate_parameters": climate,
        "method": {
            "missing_values_imputed": False,
            "observed_prices_separated_from_estimates": True,
            "automatic_suitability_threshold": False,
        },
    }

    series_df.to_csv(
        SERIES_FILE,
        index=False,
    )

    segments_df.to_csv(
        SEGMENTS_FILE,
        index=False,
    )

    missingness_df.to_csv(
        MISSINGNESS_FILE,
        index=False,
    )

    SUMMARY_FILE.write_text(
        json.dumps(summary, indent=4),
        encoding="utf-8",
    )

    write_report(
        df,
        series_df,
        segments_df,
        climate,
    )

    logger.info("Assessment completed successfully")

    print("\n" + "=" * 75)
    print("COMMODITY TIME-SERIES SUITABILITY SUMMARY")
    print("=" * 75)

    print(
        series_df[
            [
                "commodity",
                "series_type",
                "available_records",
                "missing_records",
                "coverage_percent",
                "longest_continuous_run_months",
                "longest_missing_gap_months",
            ]
        ].to_string(index=False)
    )

    print("\nCLIMATE COMPLETENESS")
    print(
        pd.DataFrame(climate).to_string(index=False)
    )

    print("\nOUTPUT FILES")
    print(SERIES_FILE)
    print(SEGMENTS_FILE)
    print(MISSINGNESS_FILE)
    print(REPORT_FILE)
    print(SUMMARY_FILE)

    print("=" * 75)


if __name__ == "__main__":
    main()
