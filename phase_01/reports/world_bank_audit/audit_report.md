
# World Bank Food Price Dataset Audit

## Dataset Overview

- Total Records: 10516
- Total Columns: 46
- Unique Markets: 44
- Markets with Coordinates: 43
- Start Date: 2007-01-01
- End Date: 2026-11-01
- Unique Monthly Periods: 239

## Commodity Coverage

| commodity    |   total_records |   available_records |   missing_records |   coverage_percentage |   total_markets |   markets_with_data |   markets_without_data |   minimum_observations_per_market |   maximum_observations_per_market |
|:-------------|----------------:|--------------------:|------------------:|----------------------:|----------------:|--------------------:|-----------------------:|----------------------------------:|----------------------------------:|
| rice_fao     |           10516 |                 238 |             10278 |                  2.26 |              44 |                   1 |                     43 |                                 0 |                               238 |
| rice_various |           10516 |                2382 |              8134 |                 22.65 |              44 |                  40 |                      4 |                                 0 |                               214 |
| wheat_flour  |           10516 |                1406 |              9110 |                 13.37 |              44 |                  26 |                     18 |                                 0 |                               238 |

## Quality Checks

| check_name                            | status   | observed           | expected                              | explanation                                                      |
|:--------------------------------------|:---------|:-------------------|:--------------------------------------|:-----------------------------------------------------------------|
| Total rows                            | INFO     | 10516              | Dataset row count                     | Total number of records.                                         |
| Total columns                         | INFO     | 46                 | Dataset column count                  | Total number of columns.                                         |
| Invalid dates                         | PASS     | 0                  | 0                                     | Records with invalid or missing dates.                           |
| Duplicate full rows                   | PASS     | 0                  | 0                                     | Identical duplicate records.                                     |
| Duplicate market-date keys            | PASS     | 0                  | 0                                     | A market should have at most one record per month.               |
| Total unique markets                  | INFO     | 44                 | Observed market count                 | Includes aggregate records.                                      |
| Markets without coordinates           | INFO     | ['Market Average'] | Market Average is an aggregate record | Do not treat aggregate records as physical locations.            |
| Markets with inconsistent coordinates | PASS     | []                 | No inconsistent coordinates           | Checks whether a market has multiple coordinate values.          |
| Markets with multiple geo IDs         | PASS     | []                 | One geo_id per market                 | Checks geographic identifier consistency.                        |
| Monthly completeness                  | PASS     | []                 | No missing monthly records            | Checks expected monthly records for each market.                 |
| Currency consistency                  | PASS     | ['LKR']            | One consistent currency               | Checks currency values across the dataset.                       |
| Invalid latitude values               | PASS     | 0                  | 0                                     | Latitude must be between -90 and 90.                             |
| Invalid longitude values              | PASS     | 0                  | 0                                     | Longitude must be between -180 and 180.                          |
| Negative values - rice_fao            | PASS     | 0                  | 0                                     | Negative commodity prices require investigation.                 |
| Negative values - rice_various        | PASS     | 0                  | 0                                     | Negative commodity prices require investigation.                 |
| Negative values - wheat_flour         | PASS     | 0                  | 0                                     | Negative commodity prices require investigation.                 |
| Spatial interpolation flag            | INFO     | {0: 10516}         | Inspect source documentation          | Records the observed flag values without assuming their meaning. |

## Important Notes

- Market Average is an aggregate record.
- Coordinate accuracy has not been independently verified.
- Missing commodity values require further investigation.
- Source documentation must be consulted before interpreting
  confidence, trust, interpolation and coverage fields.
- This audit does not perform data imputation.
- This audit does not select a final forecasting target.

