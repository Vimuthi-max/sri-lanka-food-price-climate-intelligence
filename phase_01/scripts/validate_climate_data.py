"""
NASA POWER Climate Data Quality Validation
Project: Sri Lanka Food Price Volatility & Climate Intelligence

Validates:
- Colombo daily climate data
- Batticaloa daily climate data

Creates:
    phase_01/data/processed/climate_quality/
    phase_01/reports/climate_quality/

Important:
- Raw input files are never modified.
- NASA POWER sentinel -999 is treated as missing.
- Duplicate dates are excluded from monthly aggregation.
- Suspicious values are flagged, not automatically deleted.
- Monthly precipitation is the sum of valid daily PRECTOTCORR.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from calendar import monthrange
from datetime import datetime, timezone

import pandas as pd


# ============================================================
# 1. PROJECT CONFIGURATION
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

PROCESSED_DIR = PROJECT_ROOT / "phase_01" / "data" / "processed"
REPORT_DIR = PROJECT_ROOT / "phase_01" / "reports" / "climate_quality"
OUTPUT_DIR = PROCESSED_DIR / "climate_quality"

START_DATE = pd.Timestamp("2007-01-01")
END_DATE = pd.Timestamp("2026-11-30")

# At least 90% of calendar days must have valid values
# before a monthly metric is accepted.
MONTHLY_COMPLETENESS_THRESHOLD = 0.90

# Expected parameters and broad physical plausibility limits.
PARAMETERS = {
    "T2M": {
        "aliases": ["T2M", "temperature", "temp"],
        "unit": "deg C",
        "minimum": -90,
        "maximum": 65,
        "aggregation": "mean",
    },
    "T2M_MAX": {
        "aliases": ["T2M_MAX", "T2M_MAXIMUM"],
        "unit": "deg C",
        "minimum": -90,
        "maximum": 70,
        "aggregation": "mean",
    },
    "T2M_MIN": {
        "aliases": ["T2M_MIN", "T2M_MINIMUM"],
        "unit": "deg C",
        "minimum": -100,
        "maximum": 65,
        "aggregation": "mean",
    },
    "PRECTOTCORR": {
        "aliases": ["PRECTOTCORR", "PRECTOT_CORR", "PRECIPITATION"],
        "unit": "mm/day",
        "minimum": 0,
        "maximum": None,
        "aggregation": "sum",
    },
    "RH2M": {
        "aliases": ["RH2M", "RELATIVE_HUMIDITY", "HUMIDITY"],
        "unit": "%",
        "minimum": 0,
        "maximum": 100,
        "aggregation": "mean",
    },
}

DATE_ALIASES = [
    "YYYYMMDD",
    "DATE",
    "DATETIME",
    "TIME",
    "PRICE_DATE",
]


# ============================================================
# 2. LOGGING
# ============================================================

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(
            REPORT_DIR / "climate_validation.log",
            encoding="utf-8",
        ),
    ],
)

logger = logging.getLogger("climate_validation")


# ============================================================
# 3. FILE DISCOVERY
# ============================================================

def find_location_file(location: str) -> Path:
    """
    Find the daily climate CSV for a location using known exact filenames first.
    """
    known_files = {
        "colombo": PROCESSED_DIR / "colombo_daily_climate_nasa_power.csv",
        "batticaloa": PROCESSED_DIR / "batticaloa_processed_20070101_20261130.csv",
    }

    if location in known_files and known_files[location].exists():
        return known_files[location]

    patterns = [
        f"{location}*daily*climate*.csv",
        f"{location}*climate*.csv",
        f"*{location}*nasa*power*.csv",
        f"*{location}*.csv",
    ]

    candidates = []
    for pattern in patterns:
        candidates.extend(PROCESSED_DIR.glob(pattern))

    candidates = sorted(
        {
            path.resolve()
            for path in candidates
            if path.is_file()
            and not path.name.startswith("~$")
            and "climate_quality" not in str(path)
        }
    )

    if not candidates:
        raise FileNotFoundError(
            f"No climate CSV found for {location}. "
            f"Expected a file in: {PROCESSED_DIR}"
        )

    if len(candidates) > 1:
        names = "\n".join(str(path) for path in candidates)
        raise RuntimeError(
            f"Multiple possible files found for {location}:\n"
            f"{names}\n"
            "Keep one clearly named daily climate CSV or "
            "update find_location_file() with the exact filename."
        )

    return candidates[0]


# ============================================================
# 4. COLUMN DETECTION
# ============================================================

def normalize_column_name(name: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(name).upper())


def find_date_column(df: pd.DataFrame) -> str:
    normalized = {
        normalize_column_name(column): column
        for column in df.columns
    }

    for alias in DATE_ALIASES:
        key = normalize_column_name(alias)
        if key in normalized:
            return normalized[key]

    for column in df.columns:
        sample = df[column].dropna().head(10)
        if sample.empty:
            continue
        parsed = pd.to_datetime(sample.astype(str), errors="coerce")
        if parsed.notna().sum() >= min(5, len(sample)):
            return column

    raise ValueError(
        f"Could not identify date column. "
        f"Available columns: {list(df.columns)}"
    )


def find_parameter_columns(df: pd.DataFrame) -> dict[str, str]:
    normalized = {
        normalize_column_name(column): column
        for column in df.columns
    }

    found = {}
    for parameter, config in PARAMETERS.items():
        for alias in config["aliases"]:
            key = normalize_column_name(alias)
            if key in normalized:
                found[parameter] = normalized[key]
                break

    missing = set(PARAMETERS) - set(found)
    if missing:
        logger.warning("Parameters not found in input: %s", sorted(missing))

    return found


# ============================================================
# 5. DATE PARSING
# ============================================================

def parse_dates(series: pd.Series, column_name: str) -> pd.Series:
    values = series.astype("string").str.strip()

    if normalize_column_name(column_name) == "YYYYMMDD":
        return pd.to_datetime(values, format="%Y%m%d", errors="coerce")

    eight_digit = values.str.fullmatch(r"\d{8}", na=False)
    result = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")

    if eight_digit.any():
        result.loc[eight_digit] = pd.to_datetime(
            values.loc[eight_digit], format="%Y%m%d", errors="coerce"
        )

    other = ~eight_digit
    if other.any():
        result.loc[other] = pd.to_datetime(values.loc[other], errors="coerce")

    return result


# ============================================================
# 6. LOAD AND STANDARDIZE
# ============================================================

def load_climate_data(location: str, file_path: Path) -> tuple[pd.DataFrame, dict]:
    logger.info("Loading %s data: %s", location, file_path)
    raw = pd.read_csv(file_path, low_memory=False)

    original_rows = len(raw)
    original_columns = list(raw.columns)

    date_column = find_date_column(raw)
    parameter_columns = find_parameter_columns(raw)

    df = pd.DataFrame(index=raw.index)
    df["date"] = parse_dates(raw[date_column], date_column)

    for parameter, source_column in parameter_columns.items():
        numeric_values = pd.to_numeric(raw[source_column], errors="coerce")
        numeric_values = numeric_values.mask(numeric_values == -999)
        df[parameter] = numeric_values

    df["location"] = location.title()
    df["source_row_number"] = range(1, len(df) + 1)

    metadata = {
        "location": location.title(),
        "source_file": str(file_path.relative_to(PROJECT_ROOT).as_posix()),
        "original_rows": original_rows,
        "original_columns": original_columns,
        "date_column": date_column,
        "parameter_columns": parameter_columns,
    }

    return df, metadata


# ============================================================
# 7. DAILY DATA QUALITY VALIDATION
# ============================================================

def validate_daily_data(
    df: pd.DataFrame,
    location: str,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    logger.info("Validating daily data for %s", location)

    invalid_dates = df["date"].isna()
    outside_period = (
        df["date"].notna()
        & ((df["date"] < START_DATE) | (df["date"] > END_DATE))
    )

    valid_date_df = df.loc[~invalid_dates & ~outside_period].copy()

    duplicate_mask = valid_date_df.duplicated(subset=["date"], keep=False)
    duplicate_rows = valid_date_df.loc[duplicate_mask].copy()
    duplicate_dates = sorted(
        valid_date_df.loc[duplicate_mask, "date"].dropna().unique()
    )

    unique_dates = (
        valid_date_df.loc[~duplicate_mask, "date"].dropna().sort_values()
    )

    expected_calendar = pd.date_range(START_DATE, END_DATE, freq="D")
    observed_dates = pd.DatetimeIndex(unique_dates.unique())
    missing_dates = expected_calendar.difference(observed_dates)

    missing_dates_df = pd.DataFrame({
        "location": location.title(),
        "missing_date": missing_dates,
    })

    parameter_summary = []
    flagged_rows = []

    for parameter, config in PARAMETERS.items():
        if parameter not in df.columns:
            parameter_summary.append({
                "location": location.title(),
                "parameter": parameter,
                "present_in_file": False,
                "unit": config["unit"],
                "missing_values": None,
                "valid_values": None,
                "below_physical_limit": None,
                "above_physical_limit": None,
                "extreme_precipitation_days_over_100mm": None,
            })
            continue

        values = df[parameter]
        below = values.notna() & (values < config["minimum"])
        above = pd.Series(False, index=df.index)
        if config["maximum"] is not None:
            above = values.notna() & (values > config["maximum"])

        extreme_precip = pd.Series(False, index=df.index)
        if parameter == "PRECTOTCORR":
            extreme_precip = values.notna() & (values > 100)

        flagged = below | above | extreme_precip

        for row_index in df.index[flagged]:
            flagged_rows.append({
                "location": location.title(),
                "date": df.loc[row_index, "date"],
                "parameter": parameter,
                "value": df.loc[row_index, parameter],
                "flag_reason": (
                    "below_physical_limit"
                    if below.loc[row_index]
                    else (
                        "above_physical_limit"
                        if above.loc[row_index]
                        else "precipitation_over_100mm_review"
                    )
                ),
            })

        parameter_summary.append({
            "location": location.title(),
            "parameter": parameter,
            "present_in_file": True,
            "unit": config["unit"],
            "missing_values": int(values.isna().sum()),
            "valid_values": int(values.notna().sum()),
            "below_physical_limit": int(below.sum()),
            "above_physical_limit": int(above.sum()),
            "extreme_precipitation_days_over_100mm": int(extreme_precip.sum()),
        })

    relationship_issues = []
    required_temperature_columns = {"T2M_MIN", "T2M", "T2M_MAX"}

    if required_temperature_columns.issubset(df.columns):
        inconsistent = (
            df["T2M_MIN"].notna()
            & df["T2M"].notna()
            & df["T2M_MAX"].notna()
            & ((df["T2M_MIN"] > df["T2M"]) | (df["T2M"] > df["T2M_MAX"]))
        )

        for row_index in df.index[inconsistent]:
            relationship_issues.append({
                "location": location.title(),
                "date": df.loc[row_index, "date"],
                "issue": "T2M_MIN_T2M_T2M_MAX_relationship",
                "T2M_MIN": df.loc[row_index, "T2M_MIN"],
                "T2M": df.loc[row_index, "T2M"],
                "T2M_MAX": df.loc[row_index, "T2M_MAX"],
            })

    quality_summary = {
        "location": location.title(),
        "total_input_rows": len(df),
        "invalid_date_rows": int(invalid_dates.sum()),
        "outside_expected_period_rows": int(outside_period.sum()),
        "duplicate_date_rows": int(duplicate_mask.sum()),
        "duplicate_unique_dates": len(duplicate_dates),
        "expected_calendar_days": len(expected_calendar),
        "unique_observed_dates": len(observed_dates),
        "missing_calendar_dates": len(missing_dates),
        "date_coverage_percent": round(
            len(observed_dates) / len(expected_calendar) * 100, 2
        ),
        "temperature_relationship_issues": len(relationship_issues),
    }

    return (
        valid_date_df,
        missing_dates_df,
        {
            "quality_summary": quality_summary,
            "parameter_summary": pd.DataFrame(parameter_summary),
            "flagged_values": pd.DataFrame(flagged_rows),
            "relationship_issues": pd.DataFrame(relationship_issues),
            "duplicate_rows": duplicate_rows,
            "duplicate_dates": duplicate_dates,
        },
    )


# ============================================================
# 8. MONTHLY AGGREGATION
# ============================================================

def build_monthly_data(
    daily_df: pd.DataFrame,
    duplicate_dates: list,
    location: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    logger.info("Building monthly data for %s", location)

    clean = daily_df.loc[~daily_df["date"].isin(duplicate_dates)].copy()
    clean = clean.loc[clean["date"].between(START_DATE, END_DATE)].copy()
    clean["month"] = clean["date"].dt.to_period("M").dt.to_timestamp()

    monthly_records = []
    completeness_records = []

    all_months = pd.date_range(
        START_DATE.to_period("M").to_timestamp(),
        END_DATE.to_period("M").to_timestamp(),
        freq="MS",
    )

    for month in all_months:
        month_data = clean.loc[clean["month"] == month]
        days_in_month = monthrange(month.year, month.month)[1]
        observed_unique_days = int(month_data["date"].nunique())

        row = {
            "location": location.title(),
            "month": month,
            "calendar_days": days_in_month,
            "observed_unique_days": observed_unique_days,
        }

        completeness_row = {
            "location": location.title(),
            "month": month,
            "calendar_days": days_in_month,
            "observed_unique_days": observed_unique_days,
            "date_coverage_ratio": observed_unique_days / days_in_month,
        }

        for parameter, config in PARAMETERS.items():
            if parameter not in clean.columns:
                row[parameter] = None
                completeness_row[f"{parameter}_valid_days"] = 0
                completeness_row[f"{parameter}_coverage_ratio"] = 0
                continue

            valid_values = month_data[parameter].dropna()
            valid_days = int(valid_values.count())
            coverage_ratio = valid_days / days_in_month

            completeness_row[f"{parameter}_valid_days"] = valid_days
            completeness_row[f"{parameter}_coverage_ratio"] = round(coverage_ratio, 4)

            if coverage_ratio < MONTHLY_COMPLETENESS_THRESHOLD:
                monthly_value = None
            elif config["aggregation"] == "sum":
                monthly_value = float(valid_values.sum())
            else:
                monthly_value = float(valid_values.mean())

            row[parameter] = monthly_value

        row["date_coverage_ratio"] = round(observed_unique_days / days_in_month, 4)

        completeness_records.append(completeness_row)
        monthly_records.append(row)

    return pd.DataFrame(monthly_records), pd.DataFrame(completeness_records)


# ============================================================
# 9. WRITE OUTPUTS
# ============================================================

def save_location_outputs(
    location: str,
    daily_df: pd.DataFrame,
    missing_dates_df: pd.DataFrame,
    validation: dict,
    monthly_df: pd.DataFrame,
    completeness_df: pd.DataFrame,
    metadata: dict,
):
    prefix = location.lower()

    validation["parameter_summary"].to_csv(
        REPORT_DIR / f"{prefix}_parameter_quality.csv", index=False
    )
    missing_dates_df.to_csv(
        REPORT_DIR / f"{prefix}_missing_dates.csv", index=False
    )
    validation["flagged_values"].to_csv(
        REPORT_DIR / f"{prefix}_flagged_values.csv", index=False
    )
    validation["relationship_issues"].to_csv(
        REPORT_DIR / f"{prefix}_temperature_relationship_issues.csv", index=False
    )
    validation["duplicate_rows"].to_csv(
        REPORT_DIR / f"{prefix}_duplicate_rows.csv", index=False
    )
    monthly_df.to_csv(
        OUTPUT_DIR / f"{prefix}_monthly_climate.csv", index=False
    )
    completeness_df.to_csv(
        REPORT_DIR / f"{prefix}_monthly_completeness.csv", index=False
    )

    metadata["quality_summary"] = validation["quality_summary"]
    metadata["duplicate_dates"] = [str(date) for date in validation["duplicate_dates"]]
    metadata["monthly_completeness_threshold"] = MONTHLY_COMPLETENESS_THRESHOLD
    metadata["generated_at_utc"] = datetime.now(timezone.utc).isoformat()

    with open(
        REPORT_DIR / f"{prefix}_validation_summary.json", "w", encoding="utf-8"
    ) as file:
        json.dump(metadata, file, indent=4, ensure_ascii=False, default=str)


# ============================================================
# 10. COMBINED REPORT
# ============================================================

def create_combined_report(
    summaries: list[dict],
    parameter_reports: list[pd.DataFrame],
    monthly_data: list[pd.DataFrame],
):
    summary_df = pd.DataFrame(summaries)
    summary_df.to_csv(REPORT_DIR / "climate_quality_summary.csv", index=False)

    parameter_df = pd.concat(parameter_reports, ignore_index=True)
    parameter_df.to_csv(REPORT_DIR / "combined_parameter_quality.csv", index=False)

    monthly_combined = pd.concat(monthly_data, ignore_index=True)
    monthly_combined.to_csv(OUTPUT_DIR / "combined_monthly_climate.csv", index=False)

    monthly_comparison = monthly_combined.pivot(
        index="month",
        columns="location",
        values=["T2M", "T2M_MAX", "T2M_MIN", "PRECTOTCORR", "RH2M"],
    )
    monthly_comparison.to_csv(OUTPUT_DIR / "monthly_location_comparison.csv")

    report_lines = [
        "# NASA POWER Climate Data Quality Report",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        "",
        "## Scope",
        "",
        "- Locations: Colombo and Batticaloa",
        "- Expected period: 2007-01-01 to 2026-11-30",
        "- Daily input files are not modified",
        "- Monthly aggregation requires at least 90% valid days",
        "- Duplicate dates are excluded from monthly aggregation",
        "- Suspicious values are flagged, not automatically deleted",
        "",
        "## Location-level summary",
        "",
        "```text",
        summary_df.to_string(index=False),
        "```",
        "",
        "## Parameter quality",
        "",
        "```text",
        parameter_df.to_string(index=False),
        "```",
        "",
        "## Monthly aggregation rules",
        "",
        "| Parameter | Unit | Monthly aggregation |",
        "|---|---|---|",
        "| T2M | deg C | Mean of valid daily values |",
        "| T2M_MAX | deg C | Mean of daily maximum temperatures |",
        "| T2M_MIN | deg C | Mean of daily minimum temperatures |",
        "| PRECTOTCORR | mm/day | Sum of valid daily precipitation |",
        "| RH2M | % | Mean of valid daily values |",
        "",
        "## Important limitations",
        "",
        "- NASA POWER is gridded/model-based climate data, not a direct local weather-station record.",
        "- A missing monthly value means the 90% completeness threshold was not met.",
        "- Precipitation values above 100 mm/day are review flags, not automatic errors.",
        "- Colombo and Batticaloa climate series must not be interchanged.",
        "- The monthly comparison file is for comparison only; it does not imply both locations have the same food-price observations.",
        "",
        "## Output directories",
        "",
        f"- Processed monthly data: `{OUTPUT_DIR}`",
        f"- Quality reports: `{REPORT_DIR}`",
        "",
    ]

    with open(REPORT_DIR / "climate_quality_report.md", "w", encoding="utf-8") as file:
        file.write("\n".join(report_lines))


# ============================================================
# 11. MAIN
# ============================================================

def main():
    logger.info("=" * 65)
    logger.info("NASA POWER CLIMATE QUALITY VALIDATION STARTED")
    logger.info("=" * 65)

    locations = ["colombo", "batticaloa"]

    summaries = []
    parameter_reports = []
    monthly_data = []

    for location in locations:
        file_path = find_location_file(location)
        daily_df, metadata = load_climate_data(location, file_path)
        valid_date_df, missing_dates_df, validation = validate_daily_data(
            daily_df, location
        )
        monthly_df, completeness_df = build_monthly_data(
            valid_date_df,
            validation["duplicate_dates"],
            location,
        )
        save_location_outputs(
            location,
            daily_df,
            missing_dates_df,
            validation,
            monthly_df,
            completeness_df,
            metadata,
        )
        summaries.append(validation["quality_summary"])
        parameter_reports.append(validation["parameter_summary"])
        monthly_data.append(monthly_df)

        logger.info(
            "%s completed | rows=%s | date coverage=%s%% | "
            "duplicate rows=%s | missing dates=%s",
            location.title(),
            validation["quality_summary"]["total_input_rows"],
            validation["quality_summary"]["date_coverage_percent"],
            validation["quality_summary"]["duplicate_date_rows"],
            validation["quality_summary"]["missing_calendar_dates"],
        )

    create_combined_report(summaries, parameter_reports, monthly_data)

    logger.info("=" * 65)
    logger.info("CLIMATE QUALITY VALIDATION COMPLETED")
    logger.info("Monthly outputs: %s", OUTPUT_DIR)
    logger.info("Quality reports: %s", REPORT_DIR)
    logger.info("=" * 65)


if __name__ == "__main__":
    main()
