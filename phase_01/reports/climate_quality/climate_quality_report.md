# NASA POWER Climate Data Quality Report

Generated: 2026-12-03T14:49:59.756140+00:00

## Scope

- Locations: Colombo and Batticaloa
- Expected period: 2007-01-01 to 2026-11-30
- Daily input files are not modified
- Monthly aggregation requires at least 90% valid days
- Duplicate dates are excluded from monthly aggregation
- Suspicious values are flagged, not automatically deleted

## Location-level summary

```text
  location  total_input_rows  invalid_date_rows  outside_expected_period_rows  duplicate_date_rows  duplicate_unique_dates  expected_calendar_days  unique_observed_dates  missing_calendar_dates  date_coverage_percent  temperature_relationship_issues
   Colombo              7274                  0                             0                    0                       0                    7274                   7274                       0                  100.0                                0
Batticaloa              7274                  0                             0                    0                       0                    7274                   7274                       0                  100.0                                0
```

## Parameter quality

```text
  location   parameter  present_in_file   unit  missing_values  valid_values  below_physical_limit  above_physical_limit  extreme_precipitation_days_over_100mm
   Colombo         T2M             True  deg C               0          7274                     0                     0                                      0
   Colombo     T2M_MAX             True  deg C               0          7274                     0                     0                                      0
   Colombo     T2M_MIN             True  deg C               0          7274                     0                     0                                      0
   Colombo PRECTOTCORR             True mm/day               0          7274                     0                     0                                      4
   Colombo        RH2M             True      %               0          7274                     0                     0                                      0
Batticaloa         T2M             True  deg C               0          7274                     0                     0                                      0
Batticaloa     T2M_MAX             True  deg C               0          7274                     0                     0                                      0
Batticaloa     T2M_MIN             True  deg C               0          7274                     0                     0                                      0
Batticaloa PRECTOTCORR             True mm/day               0          7274                     0                     0                                     13
Batticaloa        RH2M             True      %               0          7274                     0                     0                                      0
```

## Monthly aggregation rules

| Parameter | Unit | Monthly aggregation |
|---|---|---|
| T2M | deg C | Mean of valid daily values |
| T2M_MAX | deg C | Mean of daily maximum temperatures |
| T2M_MIN | deg C | Mean of daily minimum temperatures |
| PRECTOTCORR | mm/day | Sum of valid daily precipitation |
| RH2M | % | Mean of valid daily values |

## Important limitations

- NASA POWER is gridded/model-based climate data, not a direct local weather-station record.
- A missing monthly value means the 90% completeness threshold was not met.
- Precipitation values above 100 mm/day are review flags, not automatic errors.
- Colombo and Batticaloa climate series must not be interchanged.
- The monthly comparison file is for comparison only; it does not imply both locations have the same food-price observations.

## Output directories

- Processed monthly data: `D:\NASA_POWER\phase_01\data\processed\climate_quality`
- Quality reports: `D:\NASA_POWER\phase_01\reports\climate_quality`
