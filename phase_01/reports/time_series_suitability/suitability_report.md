# Commodity Time-Series Suitability Assessment

## Assessment scope

- Market: Colombo City
- Frequency: Monthly
- Period: 2007-01-01 to 2026-11-01
- Total calendar months: 239
- Observed prices and closing estimates assessed separately
- No missing price values were imputed

## Commodity series assessment

| Commodity | Series type | Available | Missing | Coverage | Longest continuous run | Longest gap |
|---|---|---:|---:|---:|---:|---:|
| Rice FAO | Observed | 238 | 1 | 99.58% | 238 | 1 |
| Rice Various | Observed | 214 | 25 | 89.54% | 186 | 14 |
| Wheat Flour | Observed | 238 | 1 | 99.58% | 238 | 1 |
| Rice FAO | Closing Estimate | 239 | 0 | 100.0% | 239 | 0 |
| Rice Various | Closing Estimate | 239 | 0 | 100.0% | 239 | 0 |
| Wheat Flour | Closing Estimate | 239 | 0 | 100.0% | 239 | 0 |

## Climate completeness

| Parameter | Available months | Missing months | Coverage |
|---|---:|---:|---:|
| T2M | 239 | 0 | 100.0% |
| T2M_MAX | 239 | 0 | 100.0% |
| T2M_MIN | 239 | 0 | 100.0% |
| PRECTOTCORR | 239 | 0 | 100.0% |
| RH2M | 239 | 0 | 100.0% |

## Continuous observed-price periods

### rice_fao_observed
- 2007-01-01 to 2026-10-01: 238 months

### rice_various_observed
- 2007-01-01 to 2022-06-01: 186 months
- 2023-06-01 to 2025-09-01: 28 months

### wheat_flour_observed
- 2007-01-01 to 2026-10-01: 238 months

## Methodological interpretation

- Coverage percentage measures the proportion of months with available values.
- A continuous run measures consecutive months with available values.
- A long missing-data gap can affect time-series model training and validation.
- Closing estimates are not treated as equivalent to directly observed prices.
- Climate completeness does not guarantee that food prices are complete.
- No commodity is automatically declared suitable or unsuitable by an arbitrary threshold.
- Final model suitability requires temporal validation and sufficient usable observations.

## Research limitations

- This assessment covers Colombo City only.
- NASA POWER climate variables are gridded/model-based estimates.
- Missing observed food prices remain missing.
- This report assesses data availability, not predictive relationships or causality.
