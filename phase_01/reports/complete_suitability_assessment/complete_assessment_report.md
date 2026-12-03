# Complete Commodity Suitability & Climate Alignment Assessment

- Food-price source: `phase_01\data\raw\LKA_RTFP_mkt_2007_2026-11-17.csv`
- Physical market-month period: 2007-01 to 2026-11
- Physical markets: 43
- Colombo coordinates from source: 6.930000, 79.850000

## Colombo City: raw versus closing estimate

| Commodity | Series | Observed months | Missing months | Coverage | Longest missing run |
|---|---|---:|---:|---:|---:|
| rice_various | raw_price | 214 | 25 | 89.54% | 14 (2025-10 to 2026-11) |
| rice_various | closing_estimate | 239 | 0 | 100.0% | 0 (- to -) |
| wheat_flour | raw_price | 238 | 1 | 99.58% | 1 (2026-11 to 2026-11) |
| wheat_flour | closing_estimate | 239 | 0 | 100.0% | 0 (- to -) |
| rice_fao | raw_price | 238 | 1 | 99.58% | 1 (2026-11 to 2026-11) |
| rice_fao | closing_estimate | 239 | 0 | 100.0% | 0 (- to -) |

## Interpretation safeguards

- Raw commodity price fields and `c_*` closing estimates are reported separately.
- No missing raw price is replaced with a `c_*` estimate.
- Trust-score bands are exhaustive over the 1–10 range, with decimal scores included.
- Trust scores are not treated as proof that a price is directly observed.
- NASA POWER data are gridded/model-based estimates, not direct local station readings.
- Colombo price data are paired with climate data requested at Colombo coordinates.
- This assessment does not yet select the final research target or establish causality.

## Generated files

- `trust_score_distribution_exhaustive.csv`
- `market_commodity_suitability_complete.csv`
- `colombo_city_monthly_series.csv`
- `colombo_city_series_comparison.csv`
- `climate_geographic_alignment.json`
- `../processed/colombo_daily_climate_nasa_power.csv`
- `../processed/colombo_daily_climate_metadata.json`
