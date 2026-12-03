"""
Commodity-Level Price Series Suitability Assessment
===================================================

Assesses monthly availability, consecutive missing periods, and trust-score
distributions for rice_various, wheat_flour, and rice_fao, alongside their
c_* close-estimate and trust_* fields.

Default input:
    phase_01/data/raw/LKA_RTFP_mkt_2007_2026-11-17.csv

Default output:
    phase_01/reports/commodity_suitability/

Run from the repository root:
    python phase_01/scripts/assess_commodity_suitability.py

Optional:
    --input path\to\file.csv
    --output path\to\reports
    --include-national-average
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = (
    PROJECT_ROOT
    / "phase_01"
    / "data"
    / "raw"
    / "LKA_RTFP_mkt_2007_2026-11-17.csv"
)
DEFAULT_OUTPUT = (
    PROJECT_ROOT / "phase_01" / "reports" / "commodity_suitability"
)

COMMODITIES = ("rice_various", "wheat_flour", "rice_fao")
DATE_COLUMN = "price_date"
MARKET_COLUMN = "mkt_name"
GEO_ID_COLUMN = "geo_id"
NATIONAL_MARKET_NAMES = {"market average"}
NATIONAL_GEO_IDS = {"gid_lka_national_average"}

TRUST_BINS = (
    ("1-5", 1, 5),
    ("6-7", 6, 7),
    ("8-9", 8, 9),
    ("10", 10, 10),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Assess commodity-level monthly price-series suitability."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--include-national-average",
        action="store_true",
        help="Include the national Market Average as a market in the main outputs.",
    )
    return parser.parse_args()


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def load_data(input_path: Path) -> pd.DataFrame:
    if not input_path.exists():
        raise FileNotFoundError(f"Input CSV was not found: {input_path}")

    logging.info("Reading source CSV: %s", input_path)
    df = pd.read_csv(input_path, low_memory=False)

    required = {DATE_COLUMN, MARKET_COLUMN, GEO_ID_COLUMN}
    for commodity in COMMODITIES:
        required.update(
            {
                commodity,
                f"c_{commodity}",
                f"trust_{commodity}",
            }
        )

    missing_columns = sorted(required.difference(df.columns))
    if missing_columns:
        raise ValueError(
            "The source CSV is missing required columns: "
            + ", ".join(missing_columns)
        )

    df[DATE_COLUMN] = pd.to_datetime(df[DATE_COLUMN], errors="coerce")
    invalid_dates = int(df[DATE_COLUMN].isna().sum())
    if invalid_dates:
        logging.warning("Excluding %s rows with invalid dates.", invalid_dates)
        df = df.loc[df[DATE_COLUMN].notna()].copy()

    # The source is monthly. Normalize dates to month starts to avoid
    # accidental mismatches if the source contains different day values.
    df["_month"] = df[DATE_COLUMN].dt.to_period("M").dt.to_timestamp()

    for commodity in COMMODITIES:
        for column in (commodity, f"c_{commodity}", f"trust_{commodity}"):
            df[column] = pd.to_numeric(df[column], errors="coerce")

    return df


def is_national_average(df: pd.DataFrame) -> pd.Series:
    market_names = df[MARKET_COLUMN].astype("string").str.strip().str.casefold()
    geo_ids = df[GEO_ID_COLUMN].astype("string").str.strip().str.casefold()
    return (
        market_names.isin(NATIONAL_MARKET_NAMES)
        | geo_ids.isin(NATIONAL_GEO_IDS)
    )


def longest_true_run(mask: pd.Series) -> int:
    longest = 0
    current = 0
    for value in mask.fillna(True).astype(bool):
        if value:
            current += 1
            longest = max(longest, current)
        else:
            current = 0
    return longest


def missing_periods(
    market_df: pd.DataFrame,
    value_column: str,
    expected_months: pd.DatetimeIndex,
) -> list[dict[str, Any]]:
    """Return consecutive missing-value periods on a complete monthly index."""
    monthly = (
        market_df.drop_duplicates("_month")
        .set_index("_month")[value_column]
        .reindex(expected_months)
    )
    missing_mask = monthly.isna()

    periods: list[dict[str, Any]] = []
    start = None
    previous = None

    for month, is_missing in missing_mask.items():
        if is_missing and start is None:
            start = month
        if not is_missing and start is not None:
            end = previous
            periods.append(
                {
                    "missing_start": start.date().isoformat(),
                    "missing_end": end.date().isoformat(),
                    "consecutive_missing_months": int(
                        (end.year - start.year) * 12 + end.month - start.month + 1
                    ),
                }
            )
            start = None
        previous = month

    if start is not None and previous is not None:
        periods.append(
            {
                "missing_start": start.date().isoformat(),
                "missing_end": previous.date().isoformat(),
                "consecutive_missing_months": int(
                    (previous.year - start.year) * 12 + previous.month - start.month + 1
                ),
            }
        )

    return periods


def trust_statistics(
    trust: pd.Series,
    raw_price: pd.Series,
) -> dict[str, Any]:
    valid = trust.dropna()
    valid_with_raw = trust[raw_price.notna()].dropna()

    result: dict[str, Any] = {
        "trust_records": int(valid.size),
        "trust_missing_records": int(trust.isna().sum()),
        "trust_mean": round(float(valid.mean()), 4) if not valid.empty else None,
        "trust_median": round(float(valid.median()), 4) if not valid.empty else None,
        "trust_min": round(float(valid.min()), 4) if not valid.empty else None,
        "trust_max": round(float(valid.max()), 4) if not valid.empty else None,
        "trust_records_where_raw_price_available": int(valid_with_raw.size),
        "trust_mean_where_raw_price_available": (
            round(float(valid_with_raw.mean()), 4)
            if not valid_with_raw.empty
            else None
        ),
        "trust_out_of_1_to_10_range": int(
            ((valid < 1) | (valid > 10)).sum()
        ),
    }

    for label, lower, upper in TRUST_BINS:
        result[f"trust_count_{label.replace('-', '_')}"] = int(
            valid.between(lower, upper, inclusive="both").sum()
        )

    return result


def assess_group(
    market_df: pd.DataFrame,
    market_name: str,
    geo_id: str,
    commodity: str,
    expected_months: pd.DatetimeIndex,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    raw_column = commodity
    close_column = f"c_{commodity}"
    trust_column = f"trust_{commodity}"

    # A market should have at most one row per month. Duplicates are retained
    # for the duplicate check, but monthly metrics use the last source row
    # only after reporting the duplicate count.
    duplicate_month_rows = int(market_df.duplicated("_month", keep=False).sum())
    monthly_df = (
        market_df.sort_values(DATE_COLUMN)
        .drop_duplicates("_month", keep="last")
        .copy()
    )

    raw = monthly_df.set_index("_month")[raw_column].reindex(expected_months)
    close = monthly_df.set_index("_month")[close_column].reindex(expected_months)
    trust = monthly_df.set_index("_month")[trust_column].reindex(expected_months)

    raw_missing_periods = missing_periods(monthly_df, raw_column, expected_months)
    close_missing_periods = missing_periods(
        monthly_df, close_column, expected_months
    )

    raw_missing_mask = raw.isna()
    close_missing_mask = close.isna()

    stats: dict[str, Any] = {
        "market_name": market_name,
        "geo_id": geo_id,
        "commodity": commodity,
        "expected_months": int(len(expected_months)),
        "source_market_month_rows": int(len(market_df)),
        "duplicate_month_rows": duplicate_month_rows,
        "raw_available_records": int(raw.notna().sum()),
        "raw_missing_records": int(raw_missing_mask.sum()),
        "raw_coverage_percentage": round(
            float(raw.notna().mean() * 100), 2
        ),
        "raw_longest_consecutive_missing_months": longest_true_run(
            raw_missing_mask
        ),
        "raw_missing_period_count": len(raw_missing_periods),
        "close_available_records": int(close.notna().sum()),
        "close_missing_records": int(close_missing_mask.sum()),
        "close_coverage_percentage": round(
            float(close.notna().mean() * 100), 2
        ),
        "close_longest_consecutive_missing_months": longest_true_run(
            close_missing_mask
        ),
        "close_missing_period_count": len(close_missing_periods),
        "raw_and_close_both_available": int(
            (raw.notna() & close.notna()).sum()
        ),
        "raw_missing_but_close_available": int(
            (raw.isna() & close.notna()).sum()
        ),
        "raw_available_but_close_missing": int(
            (raw.notna() & close.isna()).sum()
        ),
    }

    stats.update(trust_statistics(trust, raw))

    gap_rows: list[dict[str, Any]] = []
    for field_type, periods in (
        ("raw_price", raw_missing_periods),
        ("close_estimate", close_missing_periods),
    ):
        for period in periods:
            gap_rows.append(
                {
                    "market_name": market_name,
                    "geo_id": geo_id,
                    "commodity": commodity,
                    "field_type": field_type,
                    **period,
                }
            )

    return stats, gap_rows


def main() -> None:
    configure_logging()
    args = parse_args()

    df = load_data(args.input)
    national_mask = is_national_average(df)

    physical_df = df.loc[~national_mask].copy()
    national_df = df.loc[national_mask].copy()

    analysis_df = df.copy() if args.include_national_average else physical_df

    if analysis_df.empty:
        raise ValueError("No market records are available for assessment.")

    min_month = analysis_df["_month"].min()
    max_month = analysis_df["_month"].max()
    expected_months = pd.date_range(min_month, max_month, freq="MS")

    logging.info(
        "Analysing %s market entities across %s monthly periods (%s to %s).",
        analysis_df[MARKET_COLUMN].nunique(),
        len(expected_months),
        min_month.date(),
        max_month.date(),
    )

    summary_rows: list[dict[str, Any]] = []
    gap_rows: list[dict[str, Any]] = []

    for (market_name, geo_id), market_df in analysis_df.groupby(
        [MARKET_COLUMN, GEO_ID_COLUMN], dropna=False
    ):
        market_name_text = str(market_name)
        geo_id_text = str(geo_id)

        for commodity in COMMODITIES:
            stats, gaps = assess_group(
                market_df=market_df,
                market_name=market_name_text,
                geo_id=geo_id_text,
                commodity=commodity,
                expected_months=expected_months,
            )
            summary_rows.append(stats)
            gap_rows.extend(gaps)

    summary = pd.DataFrame(summary_rows)
    gaps = pd.DataFrame(
        gap_rows,
        columns=[
            "market_name",
            "geo_id",
            "commodity",
            "field_type",
            "missing_start",
            "missing_end",
            "consecutive_missing_months",
        ],
    )

    # Keep national aggregate results separate unless explicitly requested.
    national_rows: list[dict[str, Any]] = []
    if not national_df.empty:
        for (market_name, geo_id), market_df in national_df.groupby(
            [MARKET_COLUMN, GEO_ID_COLUMN], dropna=False
        ):
            for commodity in COMMODITIES:
                stats, _ = assess_group(
                    market_df=market_df,
                    market_name=str(market_name),
                    geo_id=str(geo_id),
                    commodity=commodity,
                    expected_months=expected_months,
                )
                national_rows.append(stats)

    args.output.mkdir(parents=True, exist_ok=True)

    summary_path = args.output / "market_commodity_suitability.csv"
    gaps_path = args.output / "consecutive_missing_periods.csv"
    national_path = args.output / "national_average_suitability.csv"
    overview_path = args.output / "commodity_suitability_overview.csv"
    json_path = args.output / "assessment_summary.json"

    summary.to_csv(summary_path, index=False)
    gaps.to_csv(gaps_path, index=False)
    if national_rows:
        pd.DataFrame(national_rows).to_csv(national_path, index=False)

    overview = (
        summary.groupby("commodity", as_index=False)
        .agg(
            market_count=("market_name", "nunique"),
            expected_months=("expected_months", "max"),
            raw_available_records=("raw_available_records", "sum"),
            raw_missing_records=("raw_missing_records", "sum"),
            mean_raw_coverage_percentage=("raw_coverage_percentage", "mean"),
            median_raw_coverage_percentage=("raw_coverage_percentage", "median"),
            markets_with_any_raw_data=(
                "raw_available_records",
                lambda values: int((values > 0).sum()),
            ),
            markets_with_12_or_more_raw_records=(
                "raw_available_records",
                lambda values: int((values >= 12).sum()),
            ),
            close_available_records=("close_available_records", "sum"),
            mean_close_coverage_percentage=("close_coverage_percentage", "mean"),
            markets_with_any_close_estimate=(
                "close_available_records",
                lambda values: int((values > 0).sum()),
            ),
        )
    )
    overview.to_csv(overview_path, index=False)

    metadata = {
        "input_file": str(args.input),
        "analysis_start_month": min_month.date().isoformat(),
        "analysis_end_month": max_month.date().isoformat(),
        "expected_month_count": int(len(expected_months)),
        "physical_market_count": int(physical_df[MARKET_COLUMN].nunique()),
        "national_aggregate_count": int(national_df[MARKET_COLUMN].nunique()),
        "national_average_included_in_main_analysis": bool(
            args.include_national_average
        ),
        "commodities": list(COMMODITIES),
        "summary_rows": int(len(summary)),
        "missing_period_rows": int(len(gaps)),
        "notes": [
            "Raw commodity columns and c_* close-estimate columns are assessed separately.",
            "Trust-score distributions are reported separately from price availability.",
            "The national Market Average is excluded from physical-market analysis by default.",
            "Coverage uses a complete monthly calendar between the dataset-wide start and end months.",
            "A trust score is not treated as proof that a price is a direct observation.",
            "The script does not impute, replace, or modify source price values.",
        ],
    }
    json_path.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    logging.info("Assessment completed successfully.")
    logging.info("Market-level results: %s", summary_path)
    logging.info("Missing periods: %s", gaps_path)
    logging.info("Commodity overview: %s", overview_path)
    if national_rows:
        logging.info("National aggregate results: %s", national_path)
    logging.info("Assessment metadata: %s", json_path)

    print("\nCommodity suitability overview")
    print(overview.to_string(index=False))


if __name__ == "__main__":
    main()
