"""
World Bank Sri Lanka Food Price Dataset Audit

Purpose:
    Inspect dataset structure, market coverage, missing values,
    monthly completeness, commodity availability and data quality.

Input:
    World Bank Sri Lanka Food Price ZIP or CSV file.

Output:
    phase_01/reports/world_bank_audit/
"""

from pathlib import Path
import argparse
import json
import zipfile

import pandas as pd


# --------------------------------------------------
# 1. PROJECT CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_INPUT = (
    PROJECT_ROOT
    / "phase_01"
    / "data"
    / "raw"
    / "LKA_RTFP_mkt_2007_2026-11-17.zip"
)

DEFAULT_CSV = (
    PROJECT_ROOT
    / "phase_01"
    / "data"
    / "raw"
    / "LKA_RTFP_mkt_2007_2026-11-17.csv"
)

REPORT_DIR = (
    PROJECT_ROOT
    / "phase_01"
    / "reports"
    / "world_bank_audit"
)

COMMODITY_COLUMNS = [
    "rice_fao",
    "rice_various",
    "wheat_flour",
]

REQUIRED_COLUMNS = [
    "ISO3",
    "country",
    "adm1_name",
    "adm2_name",
    "mkt_name",
    "lat",
    "lon",
    "geo_id",
    "price_date",
    "year",
    "month",
    "currency",
    "data_coverage",
    "data_coverage_recent",
    "index_confidence_score",
    "spatially_interpolated",
    *COMMODITY_COLUMNS,
]


# --------------------------------------------------
# 2. LOAD DATA
# --------------------------------------------------

def load_dataset(input_path: Path) -> pd.DataFrame:

    if not input_path.exists():
        if input_path == DEFAULT_INPUT and DEFAULT_CSV.exists():
            input_path = DEFAULT_CSV
        else:
            raise FileNotFoundError(
                f"Dataset not found: {input_path}"
            )

    print("\n[1/7] Loading dataset...")

    if input_path.suffix.lower() == ".zip":

        with zipfile.ZipFile(input_path, "r") as archive:

            csv_files = [
                name
                for name in archive.namelist()
                if name.lower().endswith(".csv")
            ]

            if len(csv_files) != 1:
                raise ValueError(
                    "Expected exactly one CSV inside ZIP. "
                    f"Found: {len(csv_files)}"
                )

            with archive.open(csv_files[0]) as file:
                df = pd.read_csv(file)

    elif input_path.suffix.lower() == ".csv":

        df = pd.read_csv(input_path)

    else:
        raise ValueError(
            "Input must be a .zip or .csv file."
        )

    print(f"Loaded successfully: {df.shape}")

    return df


# --------------------------------------------------
# 3. VALIDATE SCHEMA AND BASIC INFORMATION
# --------------------------------------------------

def validate_schema(df: pd.DataFrame):

    missing_columns = [
        col
        for col in REQUIRED_COLUMNS
        if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    df = df.copy()

    df["price_date"] = pd.to_datetime(
        df["price_date"],
        errors="coerce"
    )

    numeric_columns = [
        "lat",
        "lon",
        "year",
        "month",
        "data_coverage",
        "data_coverage_recent",
        "index_confidence_score",
        *COMMODITY_COLUMNS,
    ]

    for col in numeric_columns:

        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    return df


# --------------------------------------------------
# 4. COLUMN MISSINGNESS REPORT
# --------------------------------------------------

def create_missingness_report(df: pd.DataFrame):

    total_rows = len(df)

    report = pd.DataFrame({
        "column": df.columns,
        "data_type": [
            str(df[col].dtype)
            for col in df.columns
        ],
        "total_rows": total_rows,
        "missing_count": [
            df[col].isna().sum()
            for col in df.columns
        ],
    })

    report["missing_percentage"] = (
        report["missing_count"]
        / total_rows
        * 100
    ).round(2)

    report["available_count"] = (
        total_rows
        - report["missing_count"]
    )

    return report.sort_values(
        "missing_percentage",
        ascending=False
    )


# --------------------------------------------------
# 5. MARKET INVENTORY
# --------------------------------------------------

def create_market_inventory(df: pd.DataFrame):

    records = []

    for market, group in df.groupby(
        "mkt_name",
        dropna=False
    ):

        records.append({

            "market_name": market,

            "latitude": group["lat"].dropna().iloc[0]
            if group["lat"].notna().any()
            else None,

            "longitude": group["lon"].dropna().iloc[0]
            if group["lon"].notna().any()
            else None,

            "geo_id": group["geo_id"].iloc[0],

            "province": group["adm1_name"].iloc[0],

            "district": group["adm2_name"].iloc[0],

            "total_records": len(group),

            "unique_months": group[
                "price_date"
            ].dt.to_period("M").nunique(),

            "first_date": group["price_date"].min(),

            "last_date": group["price_date"].max(),

            "has_coordinates": (
                group["lat"].notna().all()
                and group["lon"].notna().all()
            ),

            "missing_coordinate_records": (
                group["lat"].isna()
                | group["lon"].isna()
            ).sum(),

            "unique_geo_ids": group["geo_id"].nunique(),

            "unique_latitudes": group["lat"].nunique(),

            "unique_longitudes": group["lon"].nunique(),

        })

    return pd.DataFrame(records).sort_values(
        "market_name"
    )


# --------------------------------------------------
# 6. COMMODITY COVERAGE
# --------------------------------------------------

def create_commodity_reports(df: pd.DataFrame):

    market_groups = df.groupby("mkt_name")

    summary_records = []
    market_records = []

    total_rows = len(df)
    total_markets = df["mkt_name"].nunique()

    for commodity in COMMODITY_COLUMNS:

        available = df[commodity].notna().sum()

        missing = df[commodity].isna().sum()

        market_counts = market_groups[
            commodity
        ].apply(lambda x: x.notna().sum())

        active_markets = (
            market_counts > 0
        ).sum()

        summary_records.append({

            "commodity": commodity,

            "total_records": total_rows,

            "available_records": available,

            "missing_records": missing,

            "coverage_percentage": round(
                available / total_rows * 100,
                2
            ),

            "total_markets": total_markets,

            "markets_with_data": active_markets,

            "markets_without_data": (
                total_markets - active_markets
            ),

            "minimum_observations_per_market": (
                market_counts.min()
            ),

            "maximum_observations_per_market": (
                market_counts.max()
            ),

        })

        for market, group in market_groups:

            observed = group[commodity].notna().sum()

            market_records.append({

                "market_name": market,

                "commodity": commodity,

                "total_months": len(group),

                "available_records": observed,

                "missing_records": (
                    len(group) - observed
                ),

                "coverage_percentage": round(
                    observed / len(group) * 100,
                    2
                ),

                "first_available_date": (
                    group.loc[
                        group[commodity].notna(),
                        "price_date"
                    ].min()
                ),

                "last_available_date": (
                    group.loc[
                        group[commodity].notna(),
                        "price_date"
                    ].max()
                ),

            })

    return (
        pd.DataFrame(summary_records),
        pd.DataFrame(market_records)
    )


# --------------------------------------------------
# 7. MONTHLY COMPLETENESS
# --------------------------------------------------

def create_monthly_completeness(df: pd.DataFrame):

    valid_dates = df["price_date"].dropna()

    if valid_dates.empty:
        raise ValueError("No valid dates found.")

    expected_months = pd.period_range(
        start=valid_dates.min().to_period("M"),
        end=valid_dates.max().to_period("M"),
        freq="M"
    )

    records = []

    for market, group in df.groupby("mkt_name"):

        actual_months = set(
            group["price_date"]
            .dropna()
            .dt.to_period("M")
        )

        missing_months = (
            set(expected_months) - actual_months
        )

        records.append({

            "market_name": market,

            "expected_months": len(expected_months),

            "available_months": len(actual_months),

            "missing_month_count": len(missing_months),

            "missing_months": ", ".join(
                sorted(str(x) for x in missing_months)
            ),

            "completeness_percentage": round(
                len(actual_months)
                / len(expected_months)
                * 100,
                2
            ),

        })

    return pd.DataFrame(records).sort_values(
        "market_name"
    )


# --------------------------------------------------
# 8. DATA QUALITY CHECKS
# --------------------------------------------------

def create_quality_checks(
    df: pd.DataFrame,
    market_inventory: pd.DataFrame,
    monthly_report: pd.DataFrame
):

    checks = []

    def add_check(
        name,
        status,
        observed,
        expected,
        explanation
    ):

        checks.append({

            "check_name": name,

            "status": status,

            "observed": str(observed),

            "expected": str(expected),

            "explanation": explanation,

        })

    add_check(
        "Total rows",
        "INFO",
        len(df),
        "Dataset row count",
        "Total number of records."
    )

    add_check(
        "Total columns",
        "INFO",
        len(df.columns),
        "Dataset column count",
        "Total number of columns."
    )

    invalid_dates = df["price_date"].isna().sum()

    add_check(
        "Invalid dates",
        "PASS" if invalid_dates == 0 else "FAIL",
        invalid_dates,
        0,
        "Records with invalid or missing dates."
    )

    duplicate_rows = df.duplicated().sum()

    add_check(
        "Duplicate full rows",
        "PASS" if duplicate_rows == 0 else "WARN",
        duplicate_rows,
        0,
        "Identical duplicate records."
    )

    duplicate_keys = df.duplicated(
        ["mkt_name", "price_date"]
    ).sum()

    add_check(
        "Duplicate market-date keys",
        "PASS" if duplicate_keys == 0 else "FAIL",
        duplicate_keys,
        0,
        "A market should have at most one record per month."
    )

    total_markets = df["mkt_name"].nunique()

    markets_without_coordinates = (
        market_inventory.loc[
            ~market_inventory["has_coordinates"],
            "market_name"
        ].tolist()
    )

    add_check(
        "Total unique markets",
        "INFO",
        total_markets,
        "Observed market count",
        "Includes aggregate records."
    )

    add_check(
        "Markets without coordinates",
        "INFO",
        markets_without_coordinates,
        "Market Average is an aggregate record",
        "Do not treat aggregate records as physical locations."
    )

    inconsistent_coordinates = (
        market_inventory[
            (market_inventory["unique_latitudes"] > 1)
            | (market_inventory["unique_longitudes"] > 1)
        ]["market_name"].tolist()
    )

    add_check(
        "Markets with inconsistent coordinates",
        "PASS" if not inconsistent_coordinates else "WARN",
        inconsistent_coordinates,
        "No inconsistent coordinates",
        "Checks whether a market has multiple coordinate values."
    )

    multiple_geo_ids = (
        market_inventory[
            market_inventory["unique_geo_ids"] > 1
        ]["market_name"].tolist()
    )

    add_check(
        "Markets with multiple geo IDs",
        "PASS" if not multiple_geo_ids else "WARN",
        multiple_geo_ids,
        "One geo_id per market",
        "Checks geographic identifier consistency."
    )

    incomplete_markets = (
        monthly_report[
            monthly_report["missing_month_count"] > 0
        ]["market_name"].tolist()
    )

    add_check(
        "Monthly completeness",
        "PASS" if not incomplete_markets else "WARN",
        incomplete_markets,
        "No missing monthly records",
        "Checks expected monthly records for each market."
    )

    currencies = df["currency"].dropna().unique().tolist()

    add_check(
        "Currency consistency",
        "PASS" if len(currencies) == 1 else "WARN",
        currencies,
        "One consistent currency",
        "Checks currency values across the dataset."
    )

    invalid_latitudes = (
        df["lat"].notna()
        & ~df["lat"].between(-90, 90)
    ).sum()

    invalid_longitudes = (
        df["lon"].notna()
        & ~df["lon"].between(-180, 180)
    ).sum()

    add_check(
        "Invalid latitude values",
        "PASS" if invalid_latitudes == 0 else "FAIL",
        invalid_latitudes,
        0,
        "Latitude must be between -90 and 90."
    )

    add_check(
        "Invalid longitude values",
        "PASS" if invalid_longitudes == 0 else "FAIL",
        invalid_longitudes,
        0,
        "Longitude must be between -180 and 180."
    )

    for commodity in COMMODITY_COLUMNS:

        negative_count = (
            df[commodity].lt(0).sum()
        )

        add_check(
            f"Negative values - {commodity}",
            "PASS" if negative_count == 0 else "WARN",
            negative_count,
            0,
            "Negative commodity prices require investigation."
        )

    interpolation_values = (
        df["spatially_interpolated"]
        .value_counts(dropna=False)
        .to_dict()
    )

    add_check(
        "Spatial interpolation flag",
        "INFO",
        interpolation_values,
        "Inspect source documentation",
        "Records the observed flag values without assuming their meaning."
    )

    return pd.DataFrame(checks)


# --------------------------------------------------
# 9. GENERATE FINAL REPORT
# --------------------------------------------------

def generate_report(
    df,
    inventory,
    missingness,
    commodity_summary,
    monthly_report,
    quality_checks
):

    REPORT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    inventory.to_csv(
        REPORT_DIR / "market_inventory.csv",
        index=False
    )

    missingness.to_csv(
        REPORT_DIR / "column_missingness.csv",
        index=False
    )

    commodity_summary.to_csv(
        REPORT_DIR / "commodity_summary.csv",
        index=False
    )

    monthly_report.to_csv(
        REPORT_DIR / "monthly_completeness.csv",
        index=False
    )

    quality_checks.to_csv(
        REPORT_DIR / "data_quality_checks.csv",
        index=False
    )

    summary = {

        "dataset_name": "Sri Lanka Monthly Food Price Estimates",

        "total_rows": int(len(df)),

        "total_columns": int(len(df.columns)),

        "total_markets": int(df["mkt_name"].nunique()),

        "markets_with_coordinates": int(
            inventory["has_coordinates"].sum()
        ),

        "markets_without_coordinates": int(
            (~inventory["has_coordinates"]).sum()
        ),

        "start_date": str(df["price_date"].min().date()),

        "end_date": str(df["price_date"].max().date()),

        "unique_months": int(
            df["price_date"].dt.to_period("M").nunique()
        ),

        "duplicate_rows": int(df.duplicated().sum()),

        "duplicate_market_date_keys": int(
            df.duplicated(
                ["mkt_name", "price_date"]
            ).sum()
        ),

        "currency_values": (
            df["currency"].dropna().unique().tolist()
        ),

    }

    with open(
        REPORT_DIR / "audit_summary.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            summary,
            file,
            indent=4,
            ensure_ascii=False
        )

    report_text = f"""
# World Bank Food Price Dataset Audit

## Dataset Overview

- Total Records: {len(df)}
- Total Columns: {len(df.columns)}
- Unique Markets: {df['mkt_name'].nunique()}
- Markets with Coordinates: {inventory['has_coordinates'].sum()}
- Start Date: {df['price_date'].min().date()}
- End Date: {df['price_date'].max().date()}
- Unique Monthly Periods: {df['price_date'].dt.to_period('M').nunique()}

## Commodity Coverage

{commodity_summary.to_markdown(index=False)}

## Quality Checks

{quality_checks.to_markdown(index=False)}

## Important Notes

- Market Average is an aggregate record.
- Coordinate accuracy has not been independently verified.
- Missing commodity values require further investigation.
- Source documentation must be consulted before interpreting
  confidence, trust, interpolation and coverage fields.
- This audit does not perform data imputation.
- This audit does not select a final forecasting target.

"""

    with open(
        REPORT_DIR / "audit_report.md",
        "w",
        encoding="utf-8"
    ) as file:

        file.write(report_text)

    print("\n[7/7] Reports generated successfully.")

    print(f"\nReport directory: {REPORT_DIR}")


# --------------------------------------------------
# 10. MAIN EXECUTION
# --------------------------------------------------

def main():

    parser = argparse.ArgumentParser(
        description="Audit World Bank Sri Lanka Food Price Data."
    )

    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
        help="Path to ZIP or CSV dataset."
    )

    args = parser.parse_args()

    print("=" * 60)
    print("WORLD BANK FOOD PRICE DATA AUDIT")
    print("=" * 60)

    df = load_dataset(args.input)

    print("\n[2/7] Validating schema...")

    df = validate_schema(df)

    print("\n[3/7] Creating missingness report...")

    missingness = create_missingness_report(df)

    print("\n[4/7] Creating market inventory...")

    inventory = create_market_inventory(df)

    print("\n[5/7] Creating commodity coverage reports...")

    commodity_summary, market_commodity = (
        create_commodity_reports(df)
    )

    print("\n[6/7] Checking monthly completeness...")

    monthly_report = create_monthly_completeness(df)

    quality_checks = create_quality_checks(
        df,
        inventory,
        monthly_report
    )

    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    market_commodity.to_csv(
        REPORT_DIR / "market_commodity_coverage.csv",
        index=False
    )

    generate_report(
        df,
        inventory,
        missingness,
        commodity_summary,
        monthly_report,
        quality_checks
    )

    print("\n" + "=" * 60)
    print("AUDIT SUMMARY")
    print("=" * 60)

    print(f"Rows: {len(df):,}")
    print(f"Columns: {len(df.columns)}")
    print(f"Markets: {df['mkt_name'].nunique()}")
    print(
        "Markets with coordinates:",
        inventory["has_coordinates"].sum()
    )

    print("\nCommodity Coverage:")

    print(
        commodity_summary[
            [
                "commodity",
                "available_records",
                "coverage_percentage",
                "markets_with_data"
            ]
        ].to_string(index=False)
    )

    print("\nQuality Checks:")

    print(
        quality_checks[
            ["check_name", "status", "observed"]
        ].to_string(index=False)
    )

    print("\nAudit completed.")


if __name__ == "__main__":
    main()