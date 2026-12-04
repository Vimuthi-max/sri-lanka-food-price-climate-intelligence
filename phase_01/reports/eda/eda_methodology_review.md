# EDA Methodology Review — 2026-12-04

## Scope
Reviewed and revised `phase_01/scripts/run_colombo_eda.py` using the aligned Colombo monthly dataset and the raw World Bank food-price CSV included in this project archive. This is an exploratory analysis revision, not a forecasting result or a production pipeline.

## Corrections made

1. **Removed the previous independent moving-block bootstrap p-value routine.** The former routine independently resampled x and y blocks and compared absolute correlations. That procedure did not provide a clearly justified null distribution for the reported test.
2. **Calendar-contiguous pairing.** Correlation pairs are now aligned by actual monthly timestamps. For each commodity / climate variable / lag, only the longest uninterrupted segment with both values present is used. The number of otherwise complete pairs excluded because they lie outside that segment is recorded.
3. **Calendar-month anomaly analysis.** Price month-over-month percentage changes and climate variables are centered by their full-sample calendar-month means before correlation analysis. This reduces the average seasonal cycle. These full-sample anomalies are EDA-only and must not be reused as leakage-free forecast features.
4. **Circular-shift permutation inference.** For each complete contiguous pair, every non-zero circular offset of one series is compared with the observed alignment. This tests relative phase alignment under an approximate stationarity assumption. It is exploratory and does not establish causality.
5. **Multiple testing.** Separate Benjamini-Hochberg corrections are applied to the 105 Pearson tests and the 105 Spearman tests using circular-shift p-values.
6. **Effective sample size.** The lag-1 calculation is retained only as a clearly named heuristic diagnostic. It is no longer converted into an inferential p-value.
7. **Price unit.** The raw source `components` field states `rice_fao (1 Kg...)`, `rice_various (1 KG...)`, and `wheat_flour (1 KG...)`; the report therefore labels the prices LKR per kg.
8. **Status language.** The script no longer claims that a successful execution proves research-grade validity.

## Re-run results

- Input: 239 monthly records, 2007-01 through 2026-11.
- Correlation tests: 105 Pearson and 105 Spearman.
- Every correlation test uses at least 25 contiguous paired observations.
- `rice_various_observed` has non-contiguous missing periods; excluded pairs are explicitly counted rather than compressed across gaps.
- Circular-shift BH-FDR discoveries at q < 0.05: Pearson 0/105; Spearman 0/105.
- All other EDA tables and figures were regenerated successfully.

## Interpretation
After removing the average calendar-month pattern and applying the circular-shift relative-phase test with separate BH-FDR correction, this exploratory analysis does not identify statistically significant climate-price associations at q < 0.05. This does **not** prove that climate has no effect or no forecasting value. It means this EDA stage does not provide sufficient evidence of a robust bivariate association under the selected method.

The next substantive test for the research question is rolling-origin forecasting evaluation comparing (a) a price-history / seasonality baseline and (b) the same baseline plus climate predictors. Model selection must be based on out-of-sample errors, not these correlations.

## Limitations that remain

- Circular-shift inference assumes approximate stationarity and a meaningful relative-phase null. Structural breaks can violate this assumption.
- Calendar-month mean removal reduces average seasonality but does not remove all time-varying seasonal patterns or confounding variables.
- The 105 tests are dependent because climate variables and adjacent lags are related; BH-FDR is reported as the requested correction, but its formal guarantee depends on the dependence structure.
- The seasonal ratio `current_vs_prior12m_mean_ratio` includes the current month's price in its numerator. It is only available after that price is observed and must not be used to predict that same month's price.
- Full-sample anomaly centering is descriptive and uses the entire analysis period; it is not suitable as a real-time feature engineering procedure.
- The longest-contiguous-segment rule sacrifices data when missingness splits a series. This is intentional to avoid pretending separated months are adjacent.
- Bivariate associations do not establish causality.
- NASA POWER climate values are gridded/reanalysis estimates, not direct local station measurements.
- The closing-estimate (`c_*`) price series remain sensitivity references and are not mixed into observed-price analysis.
