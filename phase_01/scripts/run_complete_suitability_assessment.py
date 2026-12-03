r"""
Commodity Suitability & Climate Alignment Assessment
====================================================

Run from the project root:
    .\.venv\Scripts\python.exe phase_01\scripts\run_complete_suitability_assessment.py

What it does:
1. Produces exhaustive trust-score distributions (including decimal scores).
2. Assesses raw and c_* estimated monthly price series for all commodities/markets.
3. Exports Colombo City monthly series and missing-period analysis.
4. Retrieves Colombo-matched daily climate data from NASA POWER using Colombo
   coordinates found in the World Bank food-price CSV.
5. Compares the Colombo climate series with any existing Batticaloa daily CSV.

The script keeps raw price fields and c_* estimates separate. It does not fill
raw-price gaps with c_* values.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Iterable

import pandas as pd
import requests


ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "phase_01" / "data" / "raw"
PROCESSED_DIR = ROOT / "phase_01" / "data" / "processed"
REPORT_DIR = ROOT / "phase_01" / "reports" / "complete_suitability_assessment"

FOOD_FILE = RAW_DIR / "LKA_RTFP_mkt_2007_2026-11-17.csv"
NASA_PARAMETERS = ["T2M", "T2M_MAX", "T2M_MIN", "PRECTOTCORR", "RH2M"]
NASA_COMMUNITY = "AG"
NASA_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"


def log(message: str) -> None:
    print(message, flush=True)


def find_column(df: pd.DataFrame, candidates: Iterable[str], purpose: str) -> str:
    normalized = {re.sub(r"[^a-z0-9]", "", str(c).lower()): c for c in df.columns}
    for candidate in candidates:
        key = re.sub(r"[^a-z0-9]", "", candidate.lower())
        if key in normalized:
            return normalized[key]
    raise ValueError(
        f"Could not identify the {purpose} column. Available columns: "
        + ", ".join(map(str, df.columns))
    )


def month_gap_summary(series: pd.Series, full_index: pd.DatetimeIndex) -> dict:
    values = pd.to_numeric(series, errors="coerce")
    values.index = pd.to_datetime(values.index)
    values = values[~values.index.duplicated(keep="first")].reindex(full_index)
    missing = values.isna()
    missing_count = int(missing.sum())
    observed_count = int(values.notna().sum())

    longest_gap = 0
    longest_start = None
    longest_end = None
    current_start = None
    current_length = 0

    for date, is_missing in missing.items():
        if is_missing:
            if current_start is None:
                current_start = date
                current_length = 1
            else:
                current_length += 1
            if current_length > longest_gap:
                longest_gap = current_length
                longest_start = current_start
                longest_end = date
        else:
            current_start = None
            current_length = 0

    return {
        "expected_months": len(full_index),
        "observed_months": observed_count,
        "missing_months": missing_count,
        "coverage_pct": round(observed_count / len(full_index) * 100, 2)
        if len(full_index) else 0.0,
        "longest_missing_run_months": longest_gap,
        "longest_missing_start": longest_start.strftime("%Y-%m") if longest_start is not None else None,
        "longest_missing_end": longest_end.strftime("%Y-%m") if longest_end is not None else None,
    }


def trust_distribution(values: pd.Series, scope: str, commodity: str) -> list[dict]:
    numeric = pd.to_numeric(values, errors="coerce").dropna()
    # Non-overlapping intervals: [1,5], (5,6], (6,7], (7,8], (8,9], (9,10].
    bins = [
        ("1_to_5", 1.0, 5.0, True),
        ("gt_5_to_6", 5.0, 6.0, False),
        ("gt_6_to_7", 6.0, 7.0, False),
        ("gt_7_to_8", 7.0, 8.0, False),
        ("gt_8_to_9", 8.0, 9.0, False),
        ("gt_9_to_10", 9.0, 10.0, False),
    ]
    rows = []
    total = len(numeric)
    for label, lower, upper, include_lower in bins:
        if include_lower:
            selected = numeric[(numeric >= lower) & (numeric <= upper)]
        else:
            selected = numeric[(numeric > lower) & (numeric <= upper)]
        count = len(selected)
        rows.append({
            "scope": scope,
            "commodity": commodity,
            "trust_band": label,
            "lower_bound": lower,
            "upper_bound": upper,
            "count": count,
            "percentage_of_non_null_scores": round(count / total * 100, 3) if total else 0.0,
            "total_non_null_scores": total,
        })

    outside = numeric[(numeric < 1) | (numeric > 10)]
    null_count = int(pd.to_numeric(values, errors="coerce").isna().sum())
    rows.append({
        "scope": scope,
        "commodity": commodity,
        "trust_band": "outside_1_to_10_or_invalid",
        "lower_bound": None,
        "upper_bound": None,
        "count": len(outside),
        "percentage_of_non_null_scores": round(len(outside) / total * 100, 3) if total else 0.0,
        "total_non_null_scores": total,
    })
    rows.append({
        "scope": scope,
        "commodity": commodity,
        "trust_band": "null_scores",
        "lower_bound": None,
        "upper_bound": None,
        "count": null_count,
        "percentage_of_non_null_scores": None,
        "total_non_null_scores": total,
    })
    return rows


def parse_nasa_power(payload: dict) -> pd.DataFrame:
    try:
        parameter_data = payload["properties"]["parameter"]
    except (KeyError, TypeError) as exc:
        raise ValueError("NASA POWER response did not contain properties.parameter") from exc

    frames = []
    for parameter in NASA_PARAMETERS:
        if parameter not in parameter_data:
            raise ValueError(f"NASA POWER response is missing parameter: {parameter}")
        s = pd.Series(parameter_data[parameter], name=parameter, dtype="float64")
        s.index = pd.to_datetime(s.index, format="%Y%m%d")
        frames.append(s)
    result = pd.concat(frames, axis=1).sort_index()
    result.index.name = "date"
    result = result.reset_index()
    # NASA POWER uses -999 for unavailable values in some responses.
    for col in NASA_PARAMETERS:
        result[col] = result[col].replace(-999, pd.NA)
    return result


def download_colombo_climate(lat: float, lon: float, start: pd.Timestamp,
                             end: pd.Timestamp) -> pd.DataFrame:
    params = {
        "parameters": ",".join(NASA_PARAMETERS),
        "community": NASA_COMMUNITY,
        "longitude": f"{lon:.6f}",
        "latitude": f"{lat:.6f}",
        "start": start.strftime("%Y%m%d"),
        "end": end.strftime("%Y%m%d"),
        "format": "JSON",
    }
    log("Requesting Colombo-matched daily climate data from NASA POWER...")
    response = requests.get(NASA_URL, params=params, timeout=120)
    response.raise_for_status()
    payload = response.json()
    frame = parse_nasa_power(payload)
    output = PROCESSED_DIR / "colombo_daily_climate_nasa_power.csv"
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output, index=False)
    metadata = {
        "source": "NASA POWER Daily Point API",
        "api_url": response.url,
        "latitude": lat,
        "longitude": lon,
        "community": NASA_COMMUNITY,
        "parameters": NASA_PARAMETERS,
        "start_date": start.strftime("%Y-%m-%d"),
        "end_date": end.strftime("%Y-%m-%d"),
        "rows": len(frame),
        "note": "Gridded/model-based NASA POWER data; not direct local weather-station observations.",
    }
    (PROCESSED_DIR / "colombo_daily_climate_metadata.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    return frame


def locate_batticaloa_csv() -> Path | None:
    if not PROCESSED_DIR.exists():
        return None
    candidates = [
        p for p in PROCESSED_DIR.glob("*.csv")
        if "batticaloa" in p.name.lower()
    ]
    return candidates[0] if candidates else None


def main() -> int:
    if not FOOD_FILE.exists():
        raise FileNotFoundError(f"Food-price CSV not found: {FOOD_FILE}")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(FOOD_FILE, low_memory=False)

    date_col = find_column(df, ["price_date", "dates", "date", "month", "period"], "date")
    market_col = find_column(df, ["market", "market_name", "mkt_name", "marketname"], "market")
    lat_col = find_column(df, ["latitude", "lat"], "latitude")
    lon_col = find_column(df, ["longitude", "lon", "long"], "longitude")

    df[date_col] = pd.to_datetime(df[date_col].astype(str).str.strip(), format="%Y-%m-%d", errors="coerce")
    df = df[df[date_col].notna()].copy()
    df["_month"] = df[date_col].dt.to_period("M").dt.to_timestamp()
    df[market_col] = df[market_col].astype(str).str.strip()

    commodities = ["rice_various", "wheat_flour", "rice_fao"]
    missing_columns = [
        c for commodity in commodities
        for c in [commodity, f"c_{commodity}", f"trust_{commodity}"]
        if c not in df.columns
    ]
    if missing_columns:
        raise ValueError("Required commodity columns are missing: " + ", ".join(missing_columns))

    physical = df[df[market_col].str.lower() != "market average"].copy()
    first_month = physical["_month"].min()
    last_month = physical["_month"].max()
    full_index = pd.date_range(first_month, last_month, freq="MS")
    log(f"Loaded {len(df):,} rows. Physical-market period: {first_month:%Y-%m} to {last_month:%Y-%m}.")
    log(f"Physical market entities: {physical[market_col].nunique()}")

    # Trust distributions for all physical-market rows, Colombo, and raw-price-present rows.
    trust_rows = []
    for commodity in commodities:
        trust_col = f"trust_{commodity}"
        raw_col = commodity
        trust_rows += trust_distribution(physical[trust_col], "all_physical_markets", commodity)
        colombo = physical[physical[market_col].str.casefold() == "colombo city"].copy()
        trust_rows += trust_distribution(colombo[trust_col], "colombo_city_all_rows", commodity)
        trust_rows += trust_distribution(
            colombo.loc[pd.to_numeric(colombo[raw_col], errors="coerce").notna(), trust_col],
            "colombo_city_raw_price_available", commodity
        )
        trust_rows += trust_distribution(
            physical.loc[pd.to_numeric(physical[raw_col], errors="coerce").notna(), trust_col],
            "all_physical_markets_raw_price_available", commodity
        )
    trust_df = pd.DataFrame(trust_rows)
    trust_path = REPORT_DIR / "trust_score_distribution_exhaustive.csv"
    trust_df.to_csv(trust_path, index=False)

    # Summary by market and commodity, keeping raw and c_* estimate coverage separate.
    market_rows = []
    for market, market_df in physical.groupby(market_col):
        market_df = market_df.sort_values("_month").drop_duplicates("_month")
        for commodity in commodities:
            raw = market_df.set_index("_month")[commodity]
            close = market_df.set_index("_month")[f"c_{commodity}"]
            raw_stats = month_gap_summary(raw, full_index)
            close_stats = month_gap_summary(close, full_index)
            trust_values = pd.to_numeric(market_df[f"trust_{commodity}"], errors="coerce").dropna()
            market_rows.append({
                "market": market,
                "commodity": commodity,
                **{f"raw_{k}": v for k, v in raw_stats.items()},
                **{f"close_estimate_{k}": v for k, v in close_stats.items()},
                "trust_count": len(trust_values),
                "trust_mean": round(trust_values.mean(), 3) if len(trust_values) else None,
                "trust_median": round(trust_values.median(), 3) if len(trust_values) else None,
                "trust_min": round(trust_values.min(), 3) if len(trust_values) else None,
                "trust_max": round(trust_values.max(), 3) if len(trust_values) else None,
                "trust_mean_where_raw_price_available": round(
                    pd.to_numeric(
                        market_df.loc[pd.to_numeric(market_df[commodity], errors="coerce").notna(),
                                      f"trust_{commodity}"], errors="coerce"
                    ).mean(), 3
                ) if pd.to_numeric(market_df[commodity], errors="coerce").notna().any() else None,
            })
    market_summary = pd.DataFrame(market_rows)
    market_summary.to_csv(REPORT_DIR / "market_commodity_suitability_complete.csv", index=False)

    # Detailed Colombo City series, including separate raw, closing estimate, and trust fields.
    colombo = physical[physical[market_col].str.casefold() == "colombo city"].copy()
    if colombo.empty:
        raise ValueError("Colombo City was not found in the market column.")
    colombo = colombo.sort_values("_month").drop_duplicates("_month").set_index("_month")
    colombo_output = pd.DataFrame(index=full_index)
    colombo_output.index.name = "month"
    for commodity in commodities:
        for suffix, source_col in [
            ("raw_price", commodity),
            ("closing_estimate", f"c_{commodity}"),
            ("trust_score", f"trust_{commodity}"),
        ]:
            colombo_output[f"{commodity}_{suffix}"] = pd.to_numeric(
                colombo[source_col], errors="coerce"
            ).reindex(full_index)
    colombo_output.to_csv(REPORT_DIR / "colombo_city_monthly_series.csv")

    colombo_stats = []
    for commodity in commodities:
        for series_type, column in [
            ("raw_price", f"{commodity}_raw_price"),
            ("closing_estimate", f"{commodity}_closing_estimate"),
        ]:
            stats = month_gap_summary(colombo_output[column], full_index)
            colombo_stats.append({
                "market": "Colombo City",
                "commodity": commodity,
                "series_type": series_type,
                **stats,
                "value_min": colombo_output[column].min(),
                "value_max": colombo_output[column].max(),
                "value_mean": colombo_output[column].mean(),
            })
    pd.DataFrame(colombo_stats).to_csv(
        REPORT_DIR / "colombo_city_series_comparison.csv", index=False
    )

    # Extract and validate Colombo coordinates from the food-price source.
    coord_rows = colombo.reset_index()
    lat_values = pd.to_numeric(coord_rows[lat_col], errors="coerce").dropna().unique()
    lon_values = pd.to_numeric(coord_rows[lon_col], errors="coerce").dropna().unique()
    if len(lat_values) != 1 or len(lon_values) != 1:
        raise ValueError(
            "Colombo City coordinates are not unique/complete in the source. "
            f"Latitudes={lat_values.tolist()}, longitudes={lon_values.tolist()}. "
            "Do not download climate data until coordinates are verified."
        )
    colombo_lat, colombo_lon = float(lat_values[0]), float(lon_values[0])

    # Use food-price period boundaries for matched daily climate extraction.
    climate_start = first_month
    # Include the complete final calendar month, not only its first day.
    climate_end = last_month + pd.offsets.MonthEnd(0)
    colombo_climate = download_colombo_climate(
        colombo_lat, colombo_lon, climate_start, climate_end
    )

    # Existing Batticaloa series is comparison context only, not a substitute for Colombo.
    batticaloa_file = locate_batticaloa_csv()
    climate_comparison = {
        "colombo_latitude": colombo_lat,
        "colombo_longitude": colombo_lon,
        "colombo_climate_rows": len(colombo_climate),
        "colombo_climate_start": str(colombo_climate["date"].min().date()),
        "colombo_climate_end": str(colombo_climate["date"].max().date()),
        "batticaloa_csv_found": str(batticaloa_file) if batticaloa_file else None,
        "geographic_alignment": "Colombo price series paired with Colombo-coordinate NASA POWER data.",
        "warning": (
            "Do not pair Colombo prices with Batticaloa climate as if they were co-located. "
            "A Batticaloa climate series is appropriate for Batticaloa prices, or only under "
            "an explicitly justified regional research design."
        ),
    }

    if batticaloa_file:
        batti = pd.read_csv(batticaloa_file, low_memory=False)
        climate_comparison["batticaloa_rows"] = len(batti)
        climate_comparison["batticaloa_columns"] = list(batti.columns)
        climate_comparison["batticaloa_file"] = batticaloa_file.name

    (REPORT_DIR / "climate_geographic_alignment.json").write_text(
        json.dumps(climate_comparison, indent=2), encoding="utf-8"
    )

    # Human-readable report with checks that can be verified.
    lines = [
        "# Complete Commodity Suitability & Climate Alignment Assessment",
        "",
        f"- Food-price source: `{FOOD_FILE.relative_to(ROOT)}`",
        f"- Physical market-month period: {first_month:%Y-%m} to {last_month:%Y-%m}",
        f"- Physical markets: {physical[market_col].nunique()}",
        f"- Colombo coordinates from source: {colombo_lat:.6f}, {colombo_lon:.6f}",
        "",
        "## Colombo City: raw versus closing estimate",
        "",
        "| Commodity | Series | Observed months | Missing months | Coverage | Longest missing run |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for row in colombo_stats:
        lines.append(
            f"| {row['commodity']} | {row['series_type']} | {row['observed_months']} "
            f"| {row['missing_months']} | {row['coverage_pct']}% "
            f"| {row['longest_missing_run_months']} "
            f"({row['longest_missing_start'] or '-'} to {row['longest_missing_end'] or '-'}) |"
        )

    lines += [
        "",
        "## Interpretation safeguards",
        "",
        "- Raw commodity price fields and `c_*` closing estimates are reported separately.",
        "- No missing raw price is replaced with a `c_*` estimate.",
        "- Trust-score bands are exhaustive over the 1–10 range, with decimal scores included.",
        "- Trust scores are not treated as proof that a price is directly observed.",
        "- NASA POWER data are gridded/model-based estimates, not direct local station readings.",
        "- Colombo price data are paired with climate data requested at Colombo coordinates.",
        "- This assessment does not yet select the final research target or establish causality.",
        "",
        "## Generated files",
        "",
        "- `trust_score_distribution_exhaustive.csv`",
        "- `market_commodity_suitability_complete.csv`",
        "- `colombo_city_monthly_series.csv`",
        "- `colombo_city_series_comparison.csv`",
        "- `climate_geographic_alignment.json`",
        "- `../processed/colombo_daily_climate_nasa_power.csv`",
        "- `../processed/colombo_daily_climate_metadata.json`",
        "",
    ]
    (REPORT_DIR / "complete_assessment_report.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )

    # Validation: trust bands must account for every valid 1..10 score.
    for commodity in commodities:
        valid = pd.to_numeric(physical[f"trust_{commodity}"], errors="coerce").dropna()
        in_range = valid[(valid >= 1) & (valid <= 10)]
        band_rows = trust_df[
            (trust_df["scope"] == "all_physical_markets")
            & (trust_df["commodity"] == commodity)
            & trust_df["trust_band"].isin([
                "1_to_5", "gt_5_to_6", "gt_6_to_7", "gt_7_to_8", "gt_8_to_9", "gt_9_to_10"
            ])
        ]
        band_total = int(band_rows["count"].sum())
        if band_total != len(in_range):
            raise AssertionError(
                f"{commodity} trust-band validation failed: "
                f"bands={band_total}, in-range scores={len(in_range)}"
            )

    log("\nAssessment completed.")
    log(f"Reports: {REPORT_DIR.relative_to(ROOT)}")
    log(f"Colombo NASA POWER daily data: {(PROCESSED_DIR / 'colombo_daily_climate_nasa_power.csv').relative_to(ROOT)}")
    log("Trust-score validation: PASS (decimal values included; 1–10 bands exhaustive).")
    log("Raw-price / c_* estimate separation: PASS (no substitution performed).")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        log(f"\nERROR: {exc}")
        log("No final commodity selection has been made.")
        raise
