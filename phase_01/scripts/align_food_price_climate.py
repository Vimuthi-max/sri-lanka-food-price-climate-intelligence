from pathlib import Path
import json
import logging

import pandas as pd


# --------------------------------------------------
# PATHS
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parents[2]

FOOD_FILE = (
    BASE_DIR
    / "phase_01/data/raw/LKA_RTFP_mkt_2007_2026-11-17.csv"
)

CLIMATE_FILE = (
    BASE_DIR
    / "phase_01/data/processed/climate_quality/colombo_monthly_climate.csv"
)

OUTPUT_DIR = BASE_DIR / "phase_01/data/processed/aligned"
REPORT_DIR = BASE_DIR / "phase_01/reports/food_price_climate_alignment"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = OUTPUT_DIR / "colombo_food_price_climate_monthly.csv"
REPORT_FILE = REPORT_DIR / "alignment_report.md"
SUMMARY_FILE = REPORT_DIR / "alignment_summary.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger(__name__)


# --------------------------------------------------
# LOAD SOURCE DATA
# --------------------------------------------------

def load_sources():
    logger.info("Loading source datasets")

    if not FOOD_FILE.exists():
        raise FileNotFoundError(FOOD_FILE)

    if not CLIMATE_FILE.exists():
        raise FileNotFoundError(CLIMATE_FILE)

    food = pd.read_csv(FOOD_FILE)
    climate = pd.read_csv(CLIMATE_FILE)

    return food, climate


# --------------------------------------------------
# PREPARE FOOD PRICE DATA
# --------------------------------------------------

def prepare_food_prices(food):
    logger.info("Preparing Colombo City food prices")

    required = [
        "mkt_name",
        "price_date",
        "currency",
        "lat",
        "lon",
        "rice_fao",
        "rice_various",
        "wheat_flour",
        "c_rice_fao",
        "c_rice_various",
        "c_wheat_flour",
        "trust_rice_fao",
        "trust_rice_various",
        "trust_wheat_flour",
    ]

    missing = set(required) - set(food.columns)

    if missing:
        raise ValueError(f"Missing food columns: {sorted(missing)}")

    colombo = food.loc[
        food["mkt_name"].astype(str).str.strip() == "Colombo City"
    ].copy()

    if colombo.empty:
        raise ValueError("Colombo City records were not found")

    colombo["month_key"] = (
        pd.to_datetime(colombo["price_date"], errors="raise")
        .dt.to_period("M")
        .dt.to_timestamp()
    )

    if colombo["month_key"].duplicated().any():
        raise ValueError("Duplicate Colombo monthly price records found")

    selected = [
        "month_key",
        "mkt_name",
        "currency",
        "lat",
        "lon",
        "rice_fao",
        "rice_various",
        "wheat_flour",
        "c_rice_fao",
        "c_rice_various",
        "c_wheat_flour",
        "trust_rice_fao",
        "trust_rice_various",
        "trust_wheat_flour",
    ]

    colombo = colombo[selected].rename(
        columns={
            "month_key": "month",
            "mkt_name": "market",
            "rice_fao": "rice_fao_observed",
            "rice_various": "rice_various_observed",
            "wheat_flour": "wheat_flour_observed",
            "c_rice_fao": "rice_fao_closing_estimate",
            "c_rice_various": "rice_various_closing_estimate",
            "c_wheat_flour": "wheat_flour_closing_estimate",
        }
    )

    return colombo


# --------------------------------------------------
# PREPARE CLIMATE DATA
# --------------------------------------------------

def prepare_climate(climate):
    logger.info("Preparing Colombo monthly climate data")

    required = [
        "location",
        "month",
        "calendar_days",
        "observed_unique_days",
        "T2M",
        "T2M_MAX",
        "T2M_MIN",
        "PRECTOTCORR",
        "RH2M",
        "date_coverage_ratio",
    ]

    missing = set(required) - set(climate.columns)

    if missing:
        raise ValueError(f"Missing climate columns: {sorted(missing)}")

    colombo = climate.loc[
        climate["location"].astype(str).str.strip().str.lower()
        == "colombo"
    ].copy()

    if colombo.empty:
        raise ValueError("Colombo climate records were not found")

    colombo["month"] = pd.to_datetime(
        colombo["month"], errors="raise"
    ).dt.to_period("M").dt.to_timestamp()

    if colombo["month"].duplicated().any():
        raise ValueError("Duplicate Colombo climate months found")

    return colombo.drop(columns=["location"])


# --------------------------------------------------
# ALIGN DATASETS
# --------------------------------------------------

def align_datasets(food, climate):
    logger.info("Aligning food prices with climate data")

    merged = food.merge(
        climate,
        on="month",
        how="left",
        validate="one_to_one",
        indicator=True,
    )

    unmatched = merged["_merge"] != "both"

    if unmatched.any():
        missing_months = merged.loc[unmatched, "month"].astype(str).tolist()
        raise ValueError(
            f"Climate data missing for food-price months: {missing_months}"
        )

    merged = merged.drop(columns=["_merge"])

    merged = merged.sort_values("month").reset_index(drop=True)

    return merged


# --------------------------------------------------
# QUALITY SUMMARY
# --------------------------------------------------

def create_quality_summary(merged):
    price_columns = [
        "rice_fao_observed",
        "rice_various_observed",
        "wheat_flour_observed",
    ]

    estimate_columns = [
        "rice_fao_closing_estimate",
        "rice_various_closing_estimate",
        "wheat_flour_closing_estimate",
    ]

    climate_columns = [
        "T2M",
        "T2M_MAX",
        "T2M_MIN",
        "PRECTOTCORR",
        "RH2M",
    ]

    summary = {
        "dataset": "Colombo Food Price and Climate Monthly Alignment",
        "rows": int(len(merged)),
        "start_month": str(merged["month"].min().date()),
        "end_month": str(merged["month"].max().date()),
        "duplicate_months": int(merged["month"].duplicated().sum()),
        "food_price_observed_records": {
            col: int(merged[col].notna().sum())
            for col in price_columns
        },
        "food_price_missing_records": {
            col: int(merged[col].isna().sum())
            for col in price_columns
        },
        "closing_estimate_records": {
            col: int(merged[col].notna().sum())
            for col in estimate_columns
        },
        "climate_missing_values": {
            col: int(merged[col].isna().sum())
            for col in climate_columns
        },
        "climate_coverage_min": float(
            merged["date_coverage_ratio"].min()
        ),
        "climate_coverage_max": float(
            merged["date_coverage_ratio"].max()
        ),
        "unmatched_climate_months": 0,
    }

    return summary


# --------------------------------------------------
# REPORT
# --------------------------------------------------

def write_report(summary):
    lines = [
        "# Colombo Food Price and Climate Alignment Report",
        "",
        "## Dataset overview",
        "",
        f"- Monthly records: {summary['rows']}",
        f"- Start month: {summary['start_month']}",
        f"- End month: {summary['end_month']}",
        f"- Duplicate months: {summary['duplicate_months']}",
        f"- Unmatched climate months: {summary['unmatched_climate_months']}",
        "",
        "## Observed food price availability",
        "",
    ]

    for col, count in summary["food_price_observed_records"].items():
        missing = summary["food_price_missing_records"][col]
        lines.append(
            f"- {col}: {count} available, {missing} missing"
        )

    lines.extend([
        "",
        "## Closing estimate availability",
        "",
    ])

    for col, count in summary["closing_estimate_records"].items():
        lines.append(f"- {col}: {count} available")

    lines.extend([
        "",
        "## Climate data quality",
        "",
    ])

    for col, count in summary["climate_missing_values"].items():
        lines.append(f"- {col}: {count} missing values")

    lines.extend([
        "",
        f"- Minimum climate date coverage: {summary['climate_coverage_min']:.3f}",
        f"- Maximum climate date coverage: {summary['climate_coverage_max']:.3f}",
        "",
        "## Methodological notes",
        "",
        "- Food prices are from Colombo City only.",
        "- Climate data are from Colombo only.",
        "- Datasets are aligned using monthly dates.",
        "- Observed food prices and closing estimates are kept separately.",
        "- Missing observed food prices are preserved; they are not imputed.",
        "- NASA POWER data are gridded/model-based climate estimates, not direct station observations.",
        "",
    ])

    REPORT_FILE.write_text("\n".join(lines), encoding="utf-8")


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():
    logger.info("Starting food price and climate alignment")

    food, climate = load_sources()

    food = prepare_food_prices(food)
    climate = prepare_climate(climate)

    merged = align_datasets(food, climate)

    summary = create_quality_summary(merged)

    if summary["duplicate_months"] != 0:
        raise ValueError("Duplicate months detected after alignment")

    merged.to_csv(OUTPUT_FILE, index=False)

    SUMMARY_FILE.write_text(
        json.dumps(summary, indent=4),
        encoding="utf-8",
    )

    write_report(summary)

    logger.info("Alignment completed successfully")
    logger.info("Output rows: %s", len(merged))
    logger.info("Output file: %s", OUTPUT_FILE)
    logger.info("Report file: %s", REPORT_FILE)

    print("\n" + "=" * 65)
    print("FOOD PRICE + CLIMATE ALIGNMENT SUMMARY")
    print("=" * 65)
    print(json.dumps(summary, indent=4))
    print("=" * 65)


if __name__ == "__main__":
    main()
