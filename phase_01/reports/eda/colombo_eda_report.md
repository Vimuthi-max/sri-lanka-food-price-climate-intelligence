# Colombo Food Price & Climate EDA Report â€” Methodology Review Version

- Generated (UTC): 2026-12-04T02:07:50.627458+00:00
- Dataset: `phase_01/data/processed/aligned/colombo_food_price_climate_monthly.csv` (239 months: `2007-01` to `2026-11`)
- Scope Note: Exploratory Data Analysis (EDA) stage only â€” not a forecasting model or production pipeline.
- Design Safeguards: Observed prices and `c_*` closing estimates analyzed separately; no missing values imputed; no outliers deleted.

## 1. Descriptive Statistics

### 1A. Observed Survey Prices (LKR per kg; source components specify 1 Kg)

```text
             variable  count  missing    mean    std  cv_percent   min  median    max  skewness
    rice_fao_observed    238        1 105.268 62.755       59.61 32.83  78.615 245.73     1.024
 wheat_flour_observed    238        1 116.858 61.575       52.69 40.18  93.265 431.72     1.801
rice_various_observed    214       25  97.892 57.545       58.78 35.12  77.020 252.08     1.602
```

### 1B. Closing Estimates (`c_*`, LKR per kg â€” Sensitivity Reference Only)

```text
                     variable  count  missing    mean    std  cv_percent   min  median    max  skewness
    rice_fao_closing_estimate    239        0 105.698 62.914       59.52 32.86   78.67 245.38     1.009
 wheat_flour_closing_estimate    239        0 115.994 57.231       49.34 40.18   93.24 293.27     1.323
rice_various_closing_estimate    239        0 111.448 67.349       60.43 35.12   81.85 252.08     1.035
```

### 1C. Colombo NASA POWER Climate Parameters

```text
   variable  count  missing    mean     std    min  median     max  skewness
        T2M    239        0  26.425   0.777 24.723  26.319  28.833     0.363
    T2M_MAX    239        0  28.807   1.016 26.995  28.565  31.901     0.952
    T2M_MIN    239        0  24.513   1.164 21.471  24.679  26.885    -0.588
PRECTOTCORR    239        0 192.476 128.016  5.500 165.450 654.350     1.162
       RH2M    239        0  83.956   3.973 70.526  85.148  90.371    -1.284
```

## 2. Gap-Safe Stationarity Diagnostics (Augmented Dickey-Fuller Test)

> **Methodological Fix:** Executed strictly on the longest unbroken contiguous segment per series (never bridging missing months). Tested under both constant (`c`) and constant + linear trend (`ct`) specifications.

```text
               series        contiguous_segment transformation regression_spec  n_obs_used  adf_statistic  p_value  reject_unit_root_at_5pct
    rice_fao_observed 2007-01 to 2026-10 (238m)          level               c         230        -0.5900 0.873234                     False
    rice_fao_observed 2007-01 to 2026-10 (238m)          level              ct         230        -1.9287 0.639687                     False
    rice_fao_observed 2007-01 to 2026-10 (238m) mom_pct_change               c         230        -5.5823 0.000001                      True
    rice_fao_observed 2007-01 to 2026-10 (238m) mom_pct_change              ct         230        -5.5787 0.000016                      True
    rice_fao_observed 2007-01 to 2026-10 (238m)       log_diff               c         228        -5.6103 0.000001                      True
    rice_fao_observed 2007-01 to 2026-10 (238m)       log_diff              ct         228        -5.6021 0.000014                      True
 wheat_flour_observed 2007-01 to 2026-10 (238m)          level               c         231        -1.8502 0.355852                     False
 wheat_flour_observed 2007-01 to 2026-10 (238m)          level              ct         231        -3.0145 0.128060                     False
 wheat_flour_observed 2007-01 to 2026-10 (238m) mom_pct_change               c         230        -4.7434 0.000070                      True
 wheat_flour_observed 2007-01 to 2026-10 (238m) mom_pct_change              ct         230        -4.7258 0.000630                      True
 wheat_flour_observed 2007-01 to 2026-10 (238m)       log_diff               c         230        -5.0236 0.000020                      True
 wheat_flour_observed 2007-01 to 2026-10 (238m)       log_diff              ct         230        -5.0056 0.000201                      True
rice_various_observed 2007-01 to 2022-06 (186m)          level               c         184         3.7909 1.000000                     False
rice_various_observed 2007-01 to 2022-06 (186m)          level              ct         184         3.1457 1.000000                     False
rice_various_observed 2007-01 to 2022-06 (186m) mom_pct_change               c         184       -14.4952 0.000000                      True
rice_various_observed 2007-01 to 2022-06 (186m) mom_pct_change              ct         184       -14.5243 0.000000                      True
rice_various_observed 2007-01 to 2022-06 (186m)       log_diff               c         184       -14.5544 0.000000                      True
rice_various_observed 2007-01 to 2022-06 (186m)       log_diff              ct         184       -14.5854 0.000000                      True
                  T2M 2007-01 to 2026-11 (239m)          level               c         224        -3.4534 0.009269                      True
                  T2M 2007-01 to 2026-11 (239m)          level              ct         224        -4.5438 0.001279                      True
              T2M_MAX 2007-01 to 2026-11 (239m)          level               c         224        -3.9158 0.001921                      True
              T2M_MAX 2007-01 to 2026-11 (239m)          level              ct         224        -4.3812 0.002346                      True
              T2M_MIN 2007-01 to 2026-11 (239m)          level               c         224        -2.8213 0.055299                     False
              T2M_MIN 2007-01 to 2026-11 (239m)          level              ct         224        -4.4641 0.001727                      True
          PRECTOTCORR 2007-01 to 2026-11 (239m)          level               c         225        -3.9524 0.001681                      True
          PRECTOTCORR 2007-01 to 2026-11 (239m)          level              ct         225        -4.3056 0.003084                      True
                 RH2M 2007-01 to 2026-11 (239m)          level               c         224        -3.7157 0.003898                      True
                 RH2M 2007-01 to 2026-11 (239m)          level              ct         224        -3.7452 0.019545                      True
```

## 3. Serial Autocorrelation Diagnostics (ACF & Ljung-Box Test)

```text
               series transformation    contiguous_span  n_contiguous  acf_lag1  acf_lag2  acf_lag3  acf_lag6  acf_lag12  ljung_box_p_lag6  ljung_box_p_lag12
    rice_fao_observed          level 2007-01 to 2026-10           238    0.9887    0.9756    0.9607    0.9102     0.8105          0.000000           0.000000
    rice_fao_observed mom_pct_change 2007-01 to 2026-10           237    0.3300    0.0817    0.0597    0.1367     0.1070          0.000002           0.000000
 wheat_flour_observed          level 2007-01 to 2026-10           238    0.9726    0.9379    0.9101    0.8020     0.6244          0.000000           0.000000
 wheat_flour_observed mom_pct_change 2007-01 to 2026-10           237    0.2605    0.0594    0.2102    0.0615    -0.0885          0.000000           0.000000
rice_various_observed          level 2007-01 to 2022-06           186    0.8948    0.7983    0.7034    0.5168     0.3865          0.000000           0.000000
rice_various_observed mom_pct_change 2007-01 to 2022-06           185   -0.0724    0.0912    0.0095   -0.0154    -0.0232          0.719419           0.695833
                  T2M          level 2007-01 to 2026-11           239    0.6939    0.2021   -0.1281   -0.0460     0.7033          0.000000           0.000000
              T2M_MAX          level 2007-01 to 2026-11           239    0.7297    0.3538    0.0244   -0.3552     0.6557          0.000000           0.000000
              T2M_MIN          level 2007-01 to 2026-11           239    0.7253    0.2174   -0.1995   -0.3017     0.8279          0.000000           0.000000
          PRECTOTCORR          level 2007-01 to 2026-11           239    0.3669   -0.1018   -0.3875    0.4511     0.4430          0.000000           0.000000
                 RH2M          level 2007-01 to 2026-11           239    0.6644    0.2538   -0.0599   -0.4048     0.6592          0.000000           0.000000
```

## 4. Outlier & Structural Shock Analysis (Flagged, Never Deleted)

```text
               series  iqr_lower_fence  iqr_upper_fence  level_iqr_flags  global_mom_z_gt_3_flags  rolling12_mom_z_gt_3_flags  max_mom_jump_pct  max_mom_drop_pct
    rice_fao_observed           -39.97           228.11                4                        5                           8             25.40            -15.16
 wheat_flour_observed            32.03           171.98               56                        4                          16             40.73            -24.95
rice_various_observed             4.50           158.15               34                        7                          11             28.34            -19.83
```

## 5. Price Volatility & Structural Regime Breakdown

> **Note:** Crisis 2022 (`2022-01` to `2022-12`) covers 12 monthly observations and is interpreted strictly as a descriptive regime finding.

```text
               series  valid_mom_obs  overall_mom_std_pct  mean_abs_mom_pct  median_abs_mom_pct  strict_6m_windows  max_strict_6m_vol_pct  strict_12m_windows  max_strict_12m_vol_pct  pre_2007_2021_std_pct  crisis_2022_12m_std_pct  post_2023_2026_std_pct
    rice_fao_observed            237                 4.58              3.00                1.80                232                  10.64                 226                    9.10                   4.48                     8.90                    2.68
 wheat_flour_observed            237                 5.38              2.49                0.81                232                  22.58                 226                   18.36                   3.77                    17.94                    2.16
rice_various_observed            212                 6.15              3.98                2.46                202                  17.04                 190                   12.08                   6.29                     8.82                    1.67
```

## 6. Annual Price & Climate Trajectory (Complete-Year Rainfall Rule)

> **Completeness Rule:** `PRECTOTCORR_complete_year_sum_mm` is reported ONLY for complete 12-month calendar years (`is_complete_year = True`). Partial year `2026` (`11` months: Janâ€“Nov) is set to `NaN` for annual rainfall total.

```text
 year  months_available  rice_fao_observed  wheat_flour_observed  rice_various_observed   T2M  T2M_MAX  T2M_MIN  RH2M  PRECTOTCORR_monthly_mean_mm  PRECTOTCORR_complete_year_sum_mm  is_complete_year
 2007                12              38.20                 50.95                  40.69 26.12    28.65    24.08 83.37                       146.18                           1754.10              True
 2008                12              62.72                 73.19                  64.59 26.03    28.31    24.17 84.51                       169.20                           2030.45              True
 2009                12              61.70                 70.54                  68.52 26.31    28.86    24.27 82.80                       163.86                           1966.27              True
 2010                12              54.17                 68.60                  59.56 26.17    28.44    24.34 84.74                       237.44                           2849.25              True
 2011                12              56.71                 83.85                  61.18 26.01    28.19    24.27 85.47                       189.20                           2270.43              True
 2012                12              56.30                 91.17                  59.31 26.25    28.66    24.33 83.29                       203.30                           2439.59              True
 2013                12              59.28                 98.15                  59.28 26.10    28.32    24.31 85.26                       184.53                           2214.40              True
 2014                12              71.78                 97.66                  71.78 26.41    28.87    24.46 83.46                       198.22                           2378.64              True
 2015                12              69.56                 87.38                  74.90 26.42    28.70    24.55 84.52                       203.41                           2440.87              True
 2016                12              72.12                 90.70                  76.75 26.65    29.15    24.69 83.02                       136.75                           1641.03              True
 2017                12              83.64                 89.33                  93.45 26.53    29.07    24.55 82.47                       153.27                           1839.22              True
 2018                12              83.35                 91.58                  84.96 26.27    28.78    24.25 83.59                       170.33                           2044.01              True
 2019                12              89.32                 94.52                  89.32 26.85    29.48    24.76 82.07                       198.08                           2377.02              True
 2020                12              99.35                 92.77                  99.51 26.80    29.33    24.76 82.65                       163.49                           1961.87              True
 2021                12             111.52                101.51                 111.40 26.40    28.63    24.59 84.91                       230.98                           2771.81              True
 2022                12             206.35                268.10                 189.86 26.24    28.49    24.42 84.66                       202.99                           2435.84              True
 2023                12             197.52                223.18                 220.89 26.63    28.99    24.73 84.47                       246.80                           2961.60              True
 2024                12             215.25                200.71                 228.85 27.12    29.52    25.19 83.92                       166.00                           1991.99              True
 2025                12             222.17                184.95                 237.20 26.49    28.75    24.65 85.33                       232.51                           2790.08              True
 2026                11             212.17                190.64                    NaN 26.72    28.97    24.94 84.68                       258.49                               NaN             False
```

## 7. Seasonal Analysis (Descriptive vs Causal Forecasting-Safe Separation)

> **Look-Ahead Leakage Prevention:** `desc_centered_ratio` (`price_t / centered_12M_MA`) is strictly for historical descriptive analysis and MUST NOT be used as a predictive feature. `current_vs_prior12m_mean_ratio` (`price_t / trailing_t-12..t-1_MA`) uses past prices only.

```text
 calendar_month month_name  climate_PRECTOTCORR_mean_mm  climate_T2M_mean_c  climate_RH2M_mean_pct  rice_fao_observed_desc_centered_ratio  rice_fao_observed_current_vs_prior12m_mean_ratio  rice_fao_observed_mean_mom_pct  wheat_flour_observed_desc_centered_ratio  wheat_flour_observed_current_vs_prior12m_mean_ratio  wheat_flour_observed_mean_mom_pct  rice_various_observed_desc_centered_ratio  rice_various_observed_current_vs_prior12m_mean_ratio  rice_various_observed_mean_mom_pct
              1        Jan                        89.89               25.27                  81.80                                 1.0560                                            1.1173                            2.77                                    1.0048                                               1.0549                               0.99                                     1.0607                                                1.1348                                5.27
              2        Feb                        78.35               26.02                  78.55                                 1.0300                                            1.0902                           -1.27                                    0.9908                                               1.0388                              -0.47                                     1.0330                                                1.1009                               -1.62
              3        Mar                       131.08               27.24                  76.70                                 0.9932                                            1.0506                           -2.93                                    0.9787                                               1.0278                              -0.39                                     1.0170                                                1.0829                               -0.64
              4        Apr                       259.51               27.59                  82.12                                 0.9937                                            1.0529                            0.54                                    0.9886                                               1.0463                               1.74                                     0.9898                                                1.0684                               -0.84
              5        May                       268.48               27.36                  86.02                                 0.9996                                            1.0546                            1.46                                    1.0001                                               1.0556                               1.93                                     0.9995                                                1.0733                                1.91
              6        Jun                       160.13               26.74                  87.18                                 1.0003                                            1.0518                            0.89                                    1.0034                                               1.0533                               0.78                                     0.9952                                                1.0634                                0.54
              7        Jul                       106.65               26.25                  87.39                                 0.9894                                            1.0392                           -0.21                                    1.0050                                               1.0512                               0.96                                     0.9734                                                1.0097                               -1.21
              8        Aug                       134.52               26.13                  87.00                                 0.9663                                            1.0118                           -1.38                                    0.9919                                               1.0325                              -0.57                                     0.9532                                                0.9902                               -0.90
              9        Sep                       183.89               26.30                  86.14                                 0.9666                                            1.0095                            0.77                                    1.0119                                               1.0626                               2.55                                     0.9563                                                0.9932                                1.24
             10        Oct                       340.72               26.25                  85.70                                 0.9845                                            1.0281                            2.66                                    1.0172                                               1.0475                               1.80                                     0.9811                                                1.0230                                3.36
             11        Nov                       359.47               26.15                  84.52                                 1.0128                                            1.0537                            4.03                                    1.0079                                               1.0347                               0.25                                     1.0204                                                1.0553                                5.17
             12        Dec                       197.28               25.74                  84.35                                 1.0371                                            1.0742                            3.28                                    1.0020                                               1.0306                               0.17                                     1.0195                                                1.0600                                1.10
```

## 8. Climateâ€“Price Lagged Correlations & Exploratory Serial-Dependence-Aware Inference

> **Analysis variables:** Price month-over-month percentage changes and climate variables are converted to calendar-month anomalies by subtracting their full-sample month-of-year means. This reduces the shared average seasonal cycle; these full-sample anomalies are for EDA only and must not be reused as leakage-free forecasting features.
> **Inference method:** For each test, only the longest calendar-contiguous set of complete anomaly pairs is retained; missing months are never compressed together. Circular-shift permutation p-values test whether the observed temporal phase alignment is unusual relative to non-zero circular offsets. This relies on approximate stationarity and is an exploratory association test, not a causal or forecasting test. Pearson and Spearman each receive a separate 105-test Benjamini-Hochberg correction.
> **Reference only:** Conventional Pearson/Spearman p-values are retained as independence-based reference values; they are not used for the primary significance conclusion. The lag-1 `N_eff` value is a rough diagnostic heuristic only, not an inferential correction.
- **Pearson (`r`, 105 tests):** Circular-shift BH-FDR $q < 0.05$: **0 / 105**
- **Spearman (`rho`, 105 tests):** Circular-shift BH-FDR $q < 0.05$: **0 / 105**

```text
         price_series climate_variable  climate_lag_months  sample_size_n contiguous_start_month contiguous_end_month  excluded_non_contiguous_pairs  effective_n_lag1_heuristic  pearson_r  pearson_p_circular_shift  pearson_fdr_q_circular_shift  spearman_rho  spearman_p_circular_shift  spearman_fdr_q_circular_shift spearman_effect_size
 wheat_flour_observed             RH2M                   1            237                2007-02              2026-10                              0                       188.9     0.1216                  0.147679                       0.99569        0.1533                   0.059072                       0.982906                 weak
    rice_fao_observed          T2M_MAX                   4            234                2007-05              2026-10                              0                       169.0     0.0744                  0.384615                       0.99569        0.1300                   0.094017                       0.982906                 weak
rice_various_observed          T2M_MAX                   4            182                2007-05              2022-06                             27                       182.0     0.0603                  0.412088                       0.99569        0.1292                   0.120879                       0.982906                 weak
    rice_fao_observed              T2M                   6            232                2007-07              2026-10                              0                       161.6     0.0787                  0.331897                       0.99569        0.1241                   0.090517                       0.982906                 weak
    rice_fao_observed             RH2M                   4            234                2007-05              2026-10                              0                       183.0    -0.0858                  0.380342                       0.99569       -0.1237                   0.188034                       0.982906                 weak
    rice_fao_observed              T2M                   5            233                2007-06              2026-10                              0                       162.1     0.0374                  0.630901                       0.99569        0.1182                   0.107296                       0.982906                 weak
    rice_fao_observed          T2M_MAX                   5            233                2007-06              2026-10                              0                       168.6     0.0242                  0.811159                       0.99569        0.1141                   0.137339                       0.982906                 weak
 wheat_flour_observed              T2M                   1            237                2007-02              2026-10                              0                       168.9    -0.1250                  0.198312                       0.99569       -0.1131                   0.181435                       0.982906                 weak
    rice_fao_observed      PRECTOTCORR                   1            237                2007-02              2026-10                              0                       212.6    -0.1189                  0.075949                       0.99569       -0.1120                   0.088608                       0.982906                 weak
    rice_fao_observed              T2M                   4            234                2007-05              2026-10                              0                       162.5     0.0648                  0.427350                       0.99569        0.1102                   0.145299                       0.982906                 weak
 wheat_flour_observed      PRECTOTCORR                   4            234                2007-05              2026-10                              0                       210.9     0.0833                  0.282051                       0.99569        0.1100                   0.123932                       0.982906                 weak
    rice_fao_observed          T2M_MAX                   6            232                2007-07              2026-10                              0                       168.0     0.0729                  0.387931                       0.99569        0.1100                   0.150862                       0.982906                 weak
```

## 9. Methodological Limitations

- NASA POWER parameters are gridded/reanalysis estimates, not direct local weather-station measurements.
- Circular-shift inference assumes approximate stationarity and tests relative temporal phase alignment; structural breaks can still complicate interpretation. Calendar-month de-seasonalization reduces average seasonality but does not remove all seasonal or time-varying effects.
- Conventional correlation p-values assume independent pairs and are reported only as reference values; the lag-1 effective-sample-size heuristic is not a formal correction.
- Bivariate lag correlations do not prove causal impact or guarantee out-of-sample forecasting improvement. Forecasting value must be tested with rolling-origin validation against a price-only baseline.
- All flagged outliers and missing survey observations are preserved without alteration.
