"""
Phase 01: Colombo Food Price & Climate Exploratory Data Analysis (EDA)
Colombo Food Price & NASA POWER Climate Series
==============================================================
Implements the documented EDA methodology and integrity checks:
1. Gap-safe ADF Stationarity Testing on unbroken contiguous segments only
   (never bridging missing months), using compatible tuple-return API and ('c', 'ct') specs.
2. Serial Autocorrelation Diagnostics (ACF lags 1..12 & Ljung-Box Q-test).
3. Calendar-contiguous climate-price pairing and circular-shift permutation tests
   (phase-alignment null; stationarity assumptions explicitly documented).
4. Annual Completeness Validation: rainfall annual sum computed for complete 12-month
   years only (`PRECTOTCORR_complete_year_sum_mm` = NaN for partial year 2026).
5. Separates centered descriptive ratios from current-price / prior-12-month ratios;
   the latter is only available when the current price is already observed.
6. Separate Multiple-Testing Correction: independent 105-test BH-FDR families for
   Pearson r and Spearman rho.
7. Strict Data Integrity Checks: duplicate months, calendar continuity, numeric coercion,
   and minimum sample size enforcement.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.tsa.stattools import acf, adfuller

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


# ==========================================================
# 1. CONFIGURATION
# ==========================================================

BASE_DIR = Path(__file__).resolve().parents[2]
INPUT_FILE = BASE_DIR / "phase_01/data/processed/aligned/colombo_food_price_climate_monthly.csv"

EDA_DIR = BASE_DIR / "phase_01/reports/eda"
TABLES_DIR = EDA_DIR / "tables"
FIGURES_DIR = EDA_DIR / "figures"

TABLES_DIR.mkdir(parents=True, exist_ok=True)
FIGURES_DIR.mkdir(parents=True, exist_ok=True)

REPORT_MD = EDA_DIR / "colombo_eda_report.md"
SUMMARY_JSON = EDA_DIR / "colombo_eda_summary.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger("colombo_eda")

OBSERVED_COLS = [
    "rice_fao_observed",
    "wheat_flour_observed",
    "rice_various_observed",
]

ESTIMATE_COLS = [
    "rice_fao_closing_estimate",
    "wheat_flour_closing_estimate",
    "rice_various_closing_estimate",
]

CLIMATE_COLS = [
    "T2M",
    "T2M_MAX",
    "T2M_MIN",
    "PRECTOTCORR",
    "RH2M",
]


# ==========================================================
# 2. DATA INTEGRITY VALIDATION & LOADING
# ==========================================================

def load_aligned_data() -> pd.DataFrame:
    logger.info("Loading and validating aligned dataset: %s", INPUT_FILE)
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Aligned dataset not found: {INPUT_FILE}")

    df = pd.read_csv(INPUT_FILE)
    required = ["month", "market", "currency", *OBSERVED_COLS, *ESTIMATE_COLS, *CLIMATE_COLS, "date_coverage_ratio"]
    missing_cols = [c for c in required if c not in df.columns]
    if missing_cols:
        raise ValueError(f"Missing required columns in aligned dataset: {missing_cols}")

    df["month"] = pd.to_datetime(df["month"], errors="raise").dt.to_period("M").dt.to_timestamp()
    df = df.sort_values("month").reset_index(drop=True)

    if df["month"].duplicated().any():
        raise ValueError("Duplicate monthly timestamps detected.")

    expected_calendar = pd.date_range(start=df["month"].min(), end=df["month"].max(), freq="MS")
    if not pd.DatetimeIndex(df["month"]).equals(expected_calendar):
        raise ValueError("Monthly calendar sequence is irregular or incomplete.")

    for col in OBSERVED_COLS + ESTIMATE_COLS + CLIMATE_COLS:
        non_null_before = int(df[col].notna().sum())
        df[col] = pd.to_numeric(df[col], errors="coerce")
        non_null_after = int(df[col].notna().sum())
        if non_null_after < non_null_before:
            raise ValueError(f"Invalid non-numeric entries detected in column '{col}'")

    df["year"] = df["month"].dt.year
    df["calendar_month"] = df["month"].dt.month
    df["ym"] = df["month"].dt.strftime("%Y-%m")
    logger.info("Validated %d continuous monthly records (%s to %s)", len(df), df["ym"].iloc[0], df["ym"].iloc[-1])
    return df


def extract_longest_contiguous_segment(df: pd.DataFrame, col: str) -> tuple[pd.Series, str, str]:
    """Returns the longest unbroken contiguous slice for `col` without bridging missing months."""
    valid = df[col].notna()
    group_id = (~valid).cumsum()
    best_idx = None
    for _, grp in df.loc[valid].groupby(group_id[valid]):
        if best_idx is None or len(grp) > len(best_idx):
            best_idx = grp.index
    if best_idx is None or len(best_idx) < 25:
        raise ValueError(f"Insufficient continuous sample size for '{col}'")
    seg = df.loc[best_idx]
    return seg[col].astype(float), str(seg["ym"].iloc[0]), str(seg["ym"].iloc[-1])


# ==========================================================
# 3. DESCRIPTIVE STATISTICS
# ==========================================================

def compute_descriptive_stats(df: pd.DataFrame) -> pd.DataFrame:
    logger.info("Computing descriptive statistics")
    rows = []
    groups = (
        [(c, "Observed") for c in OBSERVED_COLS]
        + [(c, "Closing Estimate") for c in ESTIMATE_COLS]
        + [(c, "Climate") for c in CLIMATE_COLS]
    )
    for col, category in groups:
        s = df[col].dropna()
        q25, q50, q75 = float(s.quantile(0.25)), float(s.quantile(0.50)), float(s.quantile(0.75))
        mean_v, std_v = float(s.mean()), float(s.std())
        rows.append({
            "variable": col,
            "category": category,
            "count": int(len(s)),
            "missing": int(df[col].isna().sum()),
            "mean": round(mean_v, 3),
            "std": round(std_v, 3),
            "cv_percent": round((std_v / mean_v * 100.0), 2) if mean_v != 0 else np.nan,
            "min": round(float(s.min()), 3),
            "p25": round(q25, 3),
            "median": round(q50, 3),
            "p75": round(q75, 3),
            "iqr": round(q75 - q25, 3),
            "max": round(float(s.max()), 3),
            "skewness": round(float(s.skew()), 3),
            "kurtosis": round(float(s.kurt()), 3),
        })
    return pd.DataFrame(rows)


# ==========================================================
# 4. GAP-SAFE ADF STATIONARITY TESTS (C & CT SPECIFICATIONS)
# ==========================================================

def run_adf_diagnostics(df: pd.DataFrame) -> pd.DataFrame:
    logger.info("Running gap-safe ADF stationarity diagnostics (c and ct specifications)")
    rows = []

    def _run_spec(series_name: str, category: str, seg_span: str, transform: str, s: pd.Series):
        clean = s.dropna()
        if len(clean) < 25:
            return
        for reg in ["c", "ct"]:
            res = adfuller(clean.values, regression=reg, autolag="AIC", result_object=False)
            adf_stat, p_val, used_lag, n_obs, crit_vals = float(res[0]), float(res[1]), int(res[2]), int(res[3]), res[4]
            reject_h0 = bool(p_val < 0.05)
            rows.append({
                "series": series_name,
                "category": category,
                "contiguous_segment": seg_span,
                "transformation": transform,
                "regression_spec": reg,
                "n_obs_used": n_obs,
                "selected_lags_aic": used_lag,
                "adf_statistic": round(adf_stat, 4),
                "p_value": round(p_val, 6),
                "crit_5pct": round(float(crit_vals["5%"]), 4),
                "reject_unit_root_at_5pct": reject_h0,
            })

    for col in OBSERVED_COLS:
        seg_s, start_ym, end_ym = extract_longest_contiguous_segment(df, col)
        span = f"{start_ym} to {end_ym} ({len(seg_s)}m)"
        _run_spec(col, "Observed", span, "level", seg_s)
        _run_spec(col, "Observed", span, "mom_pct_change", seg_s.pct_change() * 100.0)
        _run_spec(col, "Observed", span, "log_diff", np.log(seg_s).diff())

    for col in CLIMATE_COLS:
        seg_s, start_ym, end_ym = extract_longest_contiguous_segment(df, col)
        span = f"{start_ym} to {end_ym} ({len(seg_s)}m)"
        _run_spec(col, "Climate", span, "level", seg_s)

    return pd.DataFrame(rows)


# ==========================================================
# 5. AUTOCORRELATION DIAGNOSTICS (ACF & LJUNG-BOX)
# ==========================================================

def compute_autocorrelation_diagnostics(df: pd.DataFrame) -> pd.DataFrame:
    logger.info("Computing serial autocorrelation diagnostics (ACF & Ljung-Box)")
    rows = []
    targets = []
    for col in OBSERVED_COLS:
        seg_s, start_ym, end_ym = extract_longest_contiguous_segment(df, col)
        span = f"{start_ym} to {end_ym}"
        targets.append((col, "level", span, seg_s))
        targets.append((col, "mom_pct_change", span, (seg_s.pct_change() * 100.0).dropna()))

    for col in CLIMATE_COLS:
        seg_s, start_ym, end_ym = extract_longest_contiguous_segment(df, col)
        targets.append((col, "level", f"{start_ym} to {end_ym}", seg_s))

    for name, trans, span, s in targets:
        clean = s.dropna().values
        acf_vals = acf(clean, nlags=12, fft=False)
        lb = acorr_ljungbox(clean, lags=[6, 12], return_df=True)
        rows.append({
            "series": name,
            "transformation": trans,
            "contiguous_span": span,
            "n_contiguous": int(len(clean)),
            "acf_lag1": round(float(acf_vals[1]), 4),
            "acf_lag2": round(float(acf_vals[2]), 4),
            "acf_lag3": round(float(acf_vals[3]), 4),
            "acf_lag6": round(float(acf_vals[6]), 4),
            "acf_lag12": round(float(acf_vals[12]), 4),
            "ljung_box_p_lag6": round(float(lb.loc[6, "lb_pvalue"]), 6),
            "ljung_box_p_lag12": round(float(lb.loc[12, "lb_pvalue"]), 6),
        })
    return pd.DataFrame(rows)


# ==========================================================
# 6. OUTLIER & SHOCK DETECTION (FLAGGED, NEVER DELETED)
# ==========================================================

def detect_outliers(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    logger.info("Detecting level IQR, global MoM Z-score, and causal 12M rolling Z-score outliers")
    events = []
    summary_rows = []

    for col in OBSERVED_COLS:
        s = df[col]
        valid = s.dropna()
        q25, q75 = valid.quantile(0.25), valid.quantile(0.75)
        iqr = q75 - q25
        low_fence, high_fence = q25 - 1.5 * iqr, q75 + 1.5 * iqr

        mom_pct = s.pct_change(fill_method=None) * 100.0
        global_z = (mom_pct - mom_pct.mean()) / mom_pct.std()

        roll_mean_prev = mom_pct.shift(1).rolling(12, min_periods=12).mean()
        roll_std_prev = mom_pct.shift(1).rolling(12, min_periods=12).std()
        rolling_z = (mom_pct - roll_mean_prev) / roll_std_prev.replace(0, np.nan)

        flag_iqr = s.notna() & ((s < low_fence) | (s > high_fence))
        flag_glob_z = global_z.notna() & (global_z.abs() > 3.0)
        flag_roll_z = rolling_z.notna() & (rolling_z.abs() > 3.0)

        for idx in df.index[flag_iqr | flag_glob_z | flag_roll_z]:
            reasons = []
            if flag_iqr.loc[idx]:
                reasons.append("level_iqr")
            if flag_glob_z.loc[idx]:
                reasons.append("mom_global_z_gt_3")
            if flag_roll_z.loc[idx]:
                reasons.append("mom_rolling12_z_gt_3")
            events.append({
                "month": df.loc[idx, "ym"],
                "series": col,
                "price_lkr": round(float(s.loc[idx]), 2),
                "mom_change_pct": round(float(mom_pct.loc[idx]), 2) if pd.notna(mom_pct.loc[idx]) else None,
                "global_mom_zscore": round(float(global_z.loc[idx]), 2) if pd.notna(global_z.loc[idx]) else None,
                "rolling12_mom_zscore": round(float(rolling_z.loc[idx]), 2) if pd.notna(rolling_z.loc[idx]) else None,
                "flag_methods": ";".join(reasons),
            })

        summary_rows.append({
            "series": col,
            "iqr_lower_fence": round(float(low_fence), 2),
            "iqr_upper_fence": round(float(high_fence), 2),
            "level_iqr_flags": int(flag_iqr.sum()),
            "global_mom_z_gt_3_flags": int(flag_glob_z.sum()),
            "rolling12_mom_z_gt_3_flags": int(flag_roll_z.sum()),
            "max_mom_jump_pct": round(float(mom_pct.max()), 2),
            "max_mom_drop_pct": round(float(mom_pct.min()), 2),
        })

    return pd.DataFrame(summary_rows), pd.DataFrame(events)


# ==========================================================
# 7. VOLATILITY REGIMES & COMPLETE-YEAR ANNUAL TRENDS
# ==========================================================

def compute_volatility_regimes(df: pd.DataFrame) -> pd.DataFrame:
    logger.info("Computing strict complete-window volatility regimes")
    rows = []
    for col in OBSERVED_COLS:
        s = df[col]
        mom_pct = s.pct_change(fill_method=None) * 100.0
        abs_mom = mom_pct.abs()

        roll6_strict = mom_pct.rolling(6, min_periods=6).std()
        roll12_strict = mom_pct.rolling(12, min_periods=12).std()

        pre_2022 = mom_pct[df["year"] <= 2021]
        crisis_2022 = mom_pct[df["year"] == 2022]
        post_2023 = mom_pct[df["year"] >= 2023]

        rows.append({
            "series": col,
            "valid_mom_obs": int(mom_pct.notna().sum()),
            "overall_mom_std_pct": round(float(mom_pct.std()), 2),
            "mean_abs_mom_pct": round(float(abs_mom.mean()), 2),
            "median_abs_mom_pct": round(float(abs_mom.median()), 2),
            "strict_6m_windows": int(roll6_strict.notna().sum()),
            "max_strict_6m_vol_pct": round(float(roll6_strict.max()), 2),
            "strict_12m_windows": int(roll12_strict.notna().sum()),
            "max_strict_12m_vol_pct": round(float(roll12_strict.max()), 2),
            "pre_2007_2021_std_pct": round(float(pre_2022.std()), 2),
            "crisis_2022_12m_std_pct": round(float(crisis_2022.std()), 2),
            "post_2023_2026_std_pct": round(float(post_2023.std()), 2),
        })
    return pd.DataFrame(rows)


def compute_annual_trends(df: pd.DataFrame) -> pd.DataFrame:
    """
    Computes annual summaries with strict completeness enforcement:
    `PRECTOTCORR_complete_year_sum_mm` is populated ONLY when `months_available == 12`
    (partial year 2026 is set to NaN for annual rainfall sum so it is never compared as a full year).
    """
    logger.info("Computing annual trends with strict complete-year rainfall rule")
    agg = {
        "months_available": ("month", "count"),
        "rice_fao_observed": ("rice_fao_observed", "mean"),
        "wheat_flour_observed": ("wheat_flour_observed", "mean"),
        "rice_various_observed": ("rice_various_observed", "mean"),
        "T2M": ("T2M", "mean"),
        "T2M_MAX": ("T2M_MAX", "mean"),
        "T2M_MIN": ("T2M_MIN", "mean"),
        "RH2M": ("RH2M", "mean"),
        "PRECTOTCORR_monthly_mean_mm": ("PRECTOTCORR", "mean"),
        "PRECTOTCORR_complete_year_sum_mm": ("PRECTOTCORR", "sum"),
    }
    annual = df.groupby("year", as_index=False).agg(**agg)
    annual["is_complete_year"] = annual["months_available"] == 12
    annual.loc[~annual["is_complete_year"], "PRECTOTCORR_complete_year_sum_mm"] = np.nan
    return annual.round(2)


# ==========================================================
# 8. SEASONAL ANALYSIS (DESCRIPTIVE VS CAUSAL SEPARATION)
# ==========================================================

def compute_seasonal_analysis(df: pd.DataFrame) -> pd.DataFrame:
    logger.info("Computing separated descriptive vs causal seasonal analysis")
    work = df.copy()
    for col in OBSERVED_COLS:
        s = work[col]
        centered_ma = s.rolling(12, center=True, min_periods=12).mean()
        causal_ma = s.shift(1).rolling(12, min_periods=12).mean()
        work[f"{col}_desc_centered_ratio"] = s / centered_ma
        work[f"{col}_current_vs_prior12m_mean_ratio"] = s / causal_ma
        work[f"{col}_mom_pct"] = s.pct_change(fill_method=None) * 100.0

    rows = []
    for m in range(1, 13):
        sub = work[work["calendar_month"] == m]
        row = {
            "calendar_month": m,
            "month_name": pd.Timestamp(2020, m, 1).strftime("%b"),
            "climate_PRECTOTCORR_mean_mm": round(float(sub["PRECTOTCORR"].mean()), 2),
            "climate_T2M_mean_c": round(float(sub["T2M"].mean()), 2),
            "climate_RH2M_mean_pct": round(float(sub["RH2M"].mean()), 2),
        }
        for col in OBSERVED_COLS:
            row[f"{col}_desc_centered_ratio"] = round(float(sub[f"{col}_desc_centered_ratio"].mean()), 4)
            row[f"{col}_current_vs_prior12m_mean_ratio"] = round(float(sub[f"{col}_current_vs_prior12m_mean_ratio"].mean()), 4)
            row[f"{col}_mean_mom_pct"] = round(float(sub[f"{col}_mom_pct"].mean()), 2)
        rows.append(row)
    return pd.DataFrame(rows)


# ==========================================================
# 9. SERIAL-DEPENDENCE-AWARE CLIMATE CORRELATIONS & FDR
# ==========================================================

def benjamini_hochberg_fdr(p_values: np.ndarray) -> np.ndarray:
    n = len(p_values)
    order = np.argsort(p_values)
    ranked_p = p_values[order]
    q_vals = ranked_p * n / np.arange(1, n + 1)
    q_vals = np.minimum.accumulate(q_vals[::-1])[::-1]
    q_vals = np.clip(q_vals, 0.0, 1.0)
    out = np.empty(n, dtype=float)
    out[order] = q_vals
    return out


def effective_sample_size_neff(x: np.ndarray, y: np.ndarray) -> float:
    """Lag-1 heuristic only; not used to calculate inferential p-values."""
    n = len(x)
    if n < 10:
        return float(n)
    r1_x = np.corrcoef(x[:-1], x[1:])[0, 1]
    r1_y = np.corrcoef(y[:-1], y[1:])[0, 1]
    if not np.isfinite(r1_x) or not np.isfinite(r1_y):
        return float(n)
    denom = 1.0 + 2.0 * max(0.0, r1_x * r1_y)
    return float(max(1.0, min(float(n), n / denom)))


def circular_shift_permutation_p(
    x: np.ndarray,
    y: np.ndarray,
    method: str = "spearman",
) -> float:
    """Two-sided circular-shift test of temporal phase alignment.

    The complete paired series is kept intact and one series is circularly shifted
    relative to the other. This preserves each series' circular ordering and tests
    whether the observed temporal alignment is unusual under a relative-phase null.
    It assumes an approximately stationary series and is not a causal test.
    """
    if len(x) != len(y) or len(x) < 25:
        raise ValueError("Circular-shift test requires equal paired arrays with n >= 25")

    if method == "pearson":
        x_stat = np.asarray(x, dtype=float)
        y_stat = np.asarray(y, dtype=float)
    elif method == "spearman":
        x_stat = stats.rankdata(np.asarray(x, dtype=float))
        y_stat = stats.rankdata(np.asarray(y, dtype=float))
    else:
        raise ValueError("method must be 'pearson' or 'spearman'")

    x_centered = x_stat - x_stat.mean()
    y_centered = y_stat - y_stat.mean()
    denominator = np.sqrt(np.dot(x_centered, x_centered) * np.dot(y_centered, y_centered))
    if denominator == 0:
        return 1.0

    observed = abs(float(np.dot(x_centered, y_centered) / denominator))
    exceed = 0
    n = len(x_stat)
    # Enumerate every non-zero circular offset; observed alignment is included
    # in the plus-one numerator and the full n-shift reference distribution.
    for shift in range(1, n):
        shifted = np.roll(x_centered, shift)
        statistic = abs(float(np.dot(shifted, y_centered) / denominator))
        if statistic >= observed - 1e-12:
            exceed += 1
    return float((exceed + 1) / n)


def longest_contiguous_pair(pair: pd.DataFrame) -> pd.DataFrame:
    """Return the longest complete pair segment without skipping calendar months."""
    if pair.empty:
        return pair
    pair = pair.sort_index().copy()
    month_ord = pair.index.to_period("M").asi8
    breaks = np.r_[True, np.diff(month_ord) != 1]
    group_ids = np.cumsum(breaks)
    groups = [g for _, g in pair.groupby(group_ids)]
    return max(groups, key=len)


def classify_effect_size(r: float) -> str:
    ar = abs(r)
    if ar < 0.10:
        return "negligible"
    if ar < 0.30:
        return "weak"
    if ar < 0.50:
        return "moderate"
    return "strong"


def compute_climate_lag_correlations(df: pd.DataFrame) -> pd.DataFrame:
    logger.info("Computing calendar-contiguous climate lag correlations and circular-shift tests")
    rows = []

    calendar_month = df["month"].dt.month

    for col in OBSERVED_COLS:
        price_mom = df[col].pct_change(fill_method=None) * 100.0
        # Remove the average calendar-month pattern before testing inter-annual
        # co-movement. This is an EDA-only full-sample anomaly, not a model feature.
        price_mom_anomaly = price_mom - price_mom.groupby(calendar_month).transform("mean")

        for clim in CLIMATE_COLS:
            climate_anomaly = df[clim] - df[clim].groupby(calendar_month).transform("mean")
            for lag in range(0, 7):
                pair_all = pd.DataFrame({
                    "y": price_mom_anomaly.to_numpy(),
                    "x": climate_anomaly.shift(lag).to_numpy(),
                }, index=df["month"])
                pair_all = pair_all.replace([np.inf, -np.inf], np.nan).dropna()
                pair = longest_contiguous_pair(pair_all)
                x_arr = pair["x"].to_numpy(dtype=float)
                y_arr = pair["y"].to_numpy(dtype=float)
                n = len(pair)
                if n < 25:
                    raise ValueError(
                        f"Insufficient contiguous paired sample ({n}) for {col} vs {clim} lag {lag}"
                    )

                r_p, p_p_naive = stats.pearsonr(x_arr, y_arr)
                r_s, p_s_naive = stats.spearmanr(x_arr, y_arr)
                n_eff = effective_sample_size_neff(x_arr, y_arr)

                p_p_shift = circular_shift_permutation_p(x_arr, y_arr, method="pearson")
                p_s_shift = circular_shift_permutation_p(x_arr, y_arr, method="spearman")

                rows.append({
                    "price_series": col,
                    "target_metric": "calendar_month_deseasonalized_mom_pct_change",
                    "climate_variable": clim,
                    "climate_lag_months": lag,
                    "sample_size_n": int(n),
                    "full_pair_count_before_contiguous_filter": int(len(pair_all)),
                    "excluded_non_contiguous_pairs": int(len(pair_all) - n),
                    "contiguous_start_month": pair.index.min().strftime("%Y-%m"),
                    "contiguous_end_month": pair.index.max().strftime("%Y-%m"),
                    "effective_n_lag1_heuristic": round(n_eff, 1),
                    "pearson_r": round(float(r_p), 4),
                    "pearson_p_naive_reference_only": float(p_p_naive),
                    "pearson_p_circular_shift": float(p_p_shift),
                    "spearman_rho": round(float(r_s), 4),
                    "spearman_p_naive_reference_only": float(p_s_naive),
                    "spearman_p_circular_shift": float(p_s_shift),
                    "pearson_effect_size": classify_effect_size(float(r_p)),
                    "spearman_effect_size": classify_effect_size(float(r_s)),
                })

    corr_df = pd.DataFrame(rows)
    corr_df["pearson_fdr_q_circular_shift"] = benjamini_hochberg_fdr(
        corr_df["pearson_p_circular_shift"].to_numpy()
    )
    corr_df["spearman_fdr_q_circular_shift"] = benjamini_hochberg_fdr(
        corr_df["spearman_p_circular_shift"].to_numpy()
    )
    corr_df["pearson_sig_fdr_circular_shift_05"] = corr_df["pearson_fdr_q_circular_shift"] < 0.05
    corr_df["spearman_sig_fdr_circular_shift_05"] = corr_df["spearman_fdr_q_circular_shift"] < 0.05

    for c in [col for col in corr_df.columns if "_p_" in col or "_q_" in col]:
        corr_df[c] = corr_df[c].round(6)
    return corr_df


# ==========================================================
# 10. VISUALIZATIONS
# ==========================================================

def generate_charts(df: pd.DataFrame, season_df: pd.DataFrame, corr_df: pd.DataFrame):
    logger.info("Generating clean EDA figures")
    plt.style.use("seaborn-v0_8-whitegrid")

    fig, axes = plt.subplots(3, 1, figsize=(13, 10), sharex=True)
    specs = [
        ("rice_fao_observed", "rice_fao_closing_estimate", "Rice FAO (LKR per kg) â€” Primary Candidate"),
        ("wheat_flour_observed", "wheat_flour_closing_estimate", "Wheat Flour (LKR per kg) â€” Primary Candidate (Import Benchmark)"),
        ("rice_various_observed", "rice_various_closing_estimate", "Rice Various (LKR per kg) â€” Secondary Candidate (25 Missing Months)"),
    ]
    for ax, (obs_c, est_c, title) in zip(axes, specs):
        ax.plot(df["month"], df[est_c], color="#94a3b8", linestyle="--", linewidth=1.2, label="Closing Estimate (c_*)")
        ax.plot(df["month"], df[obs_c], color="#1d4ed8", linewidth=1.8, label="Observed Survey Price")
        ax.set_title(title, fontsize=11, fontweight="bold")
        ax.set_ylabel("LKR")
        ax.legend(loc="upper left", frameon=True)
    axes[-1].set_xlabel("Month (2007-01 to 2026-11)")
    fig.suptitle("Colombo City Monthly Food Prices: Observed vs Closing Estimates", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "01_price_trends_observed_vs_closing.png", dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    x_months = season_df["calendar_month"].to_numpy(dtype=int)
    month_labels = season_df["month_name"].tolist()

    ax1 = axes[0]
    ax1.bar(x_months, season_df["climate_PRECTOTCORR_mean_mm"].to_numpy(), color="#93c5fd")
    ax1.set_xticks(x_months)
    ax1.set_xticklabels(month_labels)
    ax1.set_ylabel("Rainfall (mm/month)", color="#1e40af")
    ax1.set_title("Colombo Seasonal Rainfall vs Detrended Rice FAO Ratio", fontweight="bold")

    ax1_t = ax1.twinx()
    ax1_t.plot(x_months, season_df["rice_fao_observed_desc_centered_ratio"].to_numpy(), color="#dc2626", marker="o", linewidth=2)
    ax1_t.axhline(1.0, color="#dc2626", linestyle=":", linewidth=0.9)
    ax1_t.set_ylabel("Descriptive Seasonal Ratio (Price / 12M Trend)", color="#dc2626")

    ax2 = axes[1]
    for col, lbl, clr in [
        ("rice_fao_observed", "Rice FAO", "#1d4ed8"),
        ("wheat_flour_observed", "Wheat Flour", "#059669"),
        ("rice_various_observed", "Rice Various", "#d97706"),
    ]:
        mom = df[col].pct_change(fill_method=None) * 100.0
        vol12 = mom.rolling(12, min_periods=12).std()
        ax2.plot(df["month"], vol12, label=lbl, color=clr, linewidth=1.6)
    ax2.set_title("Strict Complete 12-Month Rolling Volatility (Std of MoM %)", fontweight="bold")
    ax2.set_ylabel("Rolling Volatility (%)")
    ax2.legend(loc="upper left")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "02_detrended_seasonality_and_strict_volatility.png", dpi=160)
    plt.close(fig)

    sub = corr_df[corr_df["price_series"] == "rice_fao_observed"]
    piv_r = sub.pivot(index="climate_variable", columns="climate_lag_months", values="spearman_rho")
    piv_p = sub.pivot(index="climate_variable", columns="climate_lag_months", values="spearman_p_circular_shift")
    piv_q = sub.pivot(index="climate_variable", columns="climate_lag_months", values="spearman_fdr_q_circular_shift")

    fig, ax = plt.subplots(figsize=(9.5, 4.6))
    im = ax.imshow(piv_r.values, cmap="coolwarm", vmin=-0.35, vmax=0.35, aspect="auto")
    ax.set_xticks(range(len(piv_r.columns)))
    ax.set_xticklabels([f"t-{c}m" for c in piv_r.columns])
    ax.set_yticks(range(len(piv_r.index)))
    ax.set_yticklabels(piv_r.index)
    for i in range(len(piv_r.index)):
        for j in range(len(piv_r.columns)):
            rv, pv, qv = piv_r.values[i, j], piv_p.values[i, j], piv_q.values[i, j]
            star = "**" if qv < 0.05 else ("*" if pv < 0.05 else "")
            ax.text(j, i, f"{rv:.2f}{star}", ha="center", va="center", color="black", fontsize=9)
    fig.colorbar(im, ax=ax, label="Spearman rho (* circular-shift p<0.05, ** BH-FDR q<0.05)")
    ax.set_title("Rice FAO (Deseasonalized MoM %) vs Lagged Climate (Circular-Shift Test)", fontweight="bold")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "03_rice_fao_climate_lag_correlations_sig.png", dpi=160)
    plt.close(fig)


# ==========================================================
# 11. REPORT & JSON SUMMARY GENERATION
# ==========================================================

def write_report_and_json(
    df: pd.DataFrame,
    desc_df: pd.DataFrame,
    adf_df: pd.DataFrame,
    acf_df: pd.DataFrame,
    outlier_sum: pd.DataFrame,
    vol_df: pd.DataFrame,
    annual_df: pd.DataFrame,
    season_df: pd.DataFrame,
    corr_df: pd.DataFrame,
):
    obs_desc = desc_df[desc_df["category"] == "Observed"]
    est_desc = desc_df[desc_df["category"] == "Closing Estimate"]
    clim_desc = desc_df[desc_df["category"] == "Climate"]

    n_tests = len(corr_df)
    p_fdr_shift = int(corr_df["pearson_sig_fdr_circular_shift_05"].sum())
    s_fdr_shift = int(corr_df["spearman_sig_fdr_circular_shift_05"].sum())

    top_corr = (
        corr_df.assign(abs_r=corr_df["spearman_rho"].abs())
        .sort_values("abs_r", ascending=False)
        .head(12)
        .drop(columns=["abs_r"])
    )

    lines = [
        "# Colombo Food Price & Climate EDA Report â€” Methodology Review Version",
        "",
        f"- Generated (UTC): {datetime.now(timezone.utc).isoformat()}",
        f"- Dataset: `phase_01/data/processed/aligned/colombo_food_price_climate_monthly.csv` ({len(df)} months: `2007-01` to `2026-11`)",
        "- Scope Note: Exploratory Data Analysis (EDA) stage only â€” not a forecasting model or production pipeline.",
        "- Design Safeguards: Observed prices and `c_*` closing estimates analyzed separately; no missing values imputed; no outliers deleted.",
        "",
        "## 1. Descriptive Statistics",
        "",
        "### 1A. Observed Survey Prices (LKR per kg; source components specify 1 Kg)",
        "",
        "```text",
        obs_desc[["variable", "count", "missing", "mean", "std", "cv_percent", "min", "median", "max", "skewness"]].to_string(index=False),
        "```",
        "",
        "### 1B. Closing Estimates (`c_*`, LKR per kg â€” Sensitivity Reference Only)",
        "",
        "```text",
        est_desc[["variable", "count", "missing", "mean", "std", "cv_percent", "min", "median", "max", "skewness"]].to_string(index=False),
        "```",
        "",
        "### 1C. Colombo NASA POWER Climate Parameters",
        "",
        "```text",
        clim_desc[["variable", "count", "missing", "mean", "std", "min", "median", "max", "skewness"]].to_string(index=False),
        "```",
        "",
        "## 2. Gap-Safe Stationarity Diagnostics (Augmented Dickey-Fuller Test)",
        "",
        "> **Methodological Fix:** Executed strictly on the longest unbroken contiguous segment per series (never bridging missing months). Tested under both constant (`c`) and constant + linear trend (`ct`) specifications.",
        "",
        "```text",
        adf_df[["series", "contiguous_segment", "transformation", "regression_spec", "n_obs_used", "adf_statistic", "p_value", "reject_unit_root_at_5pct"]].to_string(index=False),
        "```",
        "",
        "## 3. Serial Autocorrelation Diagnostics (ACF & Ljung-Box Test)",
        "",
        "```text",
        acf_df.to_string(index=False),
        "```",
        "",
        "## 4. Outlier & Structural Shock Analysis (Flagged, Never Deleted)",
        "",
        "```text",
        outlier_sum.to_string(index=False),
        "```",
        "",
        "## 5. Price Volatility & Structural Regime Breakdown",
        "",
        "> **Note:** Crisis 2022 (`2022-01` to `2022-12`) covers 12 monthly observations and is interpreted strictly as a descriptive regime finding.",
        "",
        "```text",
        vol_df.to_string(index=False),
        "```",
        "",
        "## 6. Annual Price & Climate Trajectory (Complete-Year Rainfall Rule)",
        "",
        "> **Completeness Rule:** `PRECTOTCORR_complete_year_sum_mm` is reported ONLY for complete 12-month calendar years (`is_complete_year = True`). Partial year `2026` (`11` months: Janâ€“Nov) is set to `NaN` for annual rainfall total.",
        "",
        "```text",
        annual_df.to_string(index=False),
        "```",
        "",
        "## 7. Seasonal Analysis (Descriptive vs Causal Forecasting-Safe Separation)",
        "",
        "> **Look-Ahead Leakage Prevention:** `desc_centered_ratio` (`price_t / centered_12M_MA`) is strictly for historical descriptive analysis and MUST NOT be used as a predictive feature. `current_vs_prior12m_mean_ratio` (`price_t / trailing_t-12..t-1_MA`) uses past prices only.",
        "",
        "```text",
        season_df.to_string(index=False),
        "```",
        "",
        "## 8. Climateâ€“Price Lagged Correlations & Exploratory Serial-Dependence-Aware Inference",
        "",
        "> **Analysis variables:** Price month-over-month percentage changes and climate variables are converted to calendar-month anomalies by subtracting their full-sample month-of-year means. This reduces the shared average seasonal cycle; these full-sample anomalies are for EDA only and must not be reused as leakage-free forecasting features.",
        "> **Inference method:** For each test, only the longest calendar-contiguous set of complete anomaly pairs is retained; missing months are never compressed together. Circular-shift permutation p-values test whether the observed temporal phase alignment is unusual relative to non-zero circular offsets. This relies on approximate stationarity and is an exploratory association test, not a causal or forecasting test. Pearson and Spearman each receive a separate 105-test Benjamini-Hochberg correction.",
        "> **Reference only:** Conventional Pearson/Spearman p-values are retained as independence-based reference values; they are not used for the primary significance conclusion. The lag-1 `N_eff` value is a rough diagnostic heuristic only, not an inferential correction.",
        f"- **Pearson (`r`, {n_tests} tests):** Circular-shift BH-FDR $q < 0.05$: **{p_fdr_shift} / {n_tests}**",
        f"- **Spearman (`rho`, {n_tests} tests):** Circular-shift BH-FDR $q < 0.05$: **{s_fdr_shift} / {n_tests}**",
        "",
        "```text",
        top_corr[[
            "price_series", "climate_variable", "climate_lag_months", "sample_size_n",
            "contiguous_start_month", "contiguous_end_month", "excluded_non_contiguous_pairs",
            "effective_n_lag1_heuristic", "pearson_r", "pearson_p_circular_shift",
            "pearson_fdr_q_circular_shift", "spearman_rho", "spearman_p_circular_shift",
            "spearman_fdr_q_circular_shift", "spearman_effect_size"
        ]].to_string(index=False),
        "```",
        "",
        "## 9. Methodological Limitations",
        "",
        "- NASA POWER parameters are gridded/reanalysis estimates, not direct local weather-station measurements.",
        "- Circular-shift inference assumes approximate stationarity and tests relative temporal phase alignment; structural breaks can still complicate interpretation. Calendar-month de-seasonalization reduces average seasonality but does not remove all seasonal or time-varying effects.",
        "- Conventional correlation p-values assume independent pairs and are reported only as reference values; the lag-1 effective-sample-size heuristic is not a formal correction.",
        "- Bivariate lag correlations do not prove causal impact or guarantee out-of-sample forecasting improvement. Forecasting value must be tested with rolling-origin validation against a price-only baseline.",
        "- All flagged outliers and missing survey observations are preserved without alteration.",
        "",
    ]
    REPORT_MD.write_text("\n".join(lines), encoding="utf-8")

    summary_payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "stage": "Phase 01 - Exploratory Data Analysis (EDA only)",
        "dataset": "colombo_food_price_climate_monthly.csv",
        "rows": int(len(df)),
        "stationarity_tests": adf_df.to_dict(orient="records"),
        "autocorrelation_diagnostics": acf_df.to_dict(orient="records"),
        "outlier_summary": outlier_sum.to_dict(orient="records"),
        "volatility_regimes": vol_df.to_dict(orient="records"),
        "annual_trends": annual_df.where(pd.notna(annual_df), None).to_dict(orient="records"),
        "seasonal_analysis": season_df.to_dict(orient="records"),
        "correlation_testing_summary": {
            "tests_per_family": int(n_tests),
            "inference_method": "circular_shift_permutation_relative_phase_null",
            "pearson_fdr_q_lt_05_circular_shift": p_fdr_shift,
            "spearman_fdr_q_lt_05_circular_shift": s_fdr_shift,
            "naive_p_values_are_reference_only": True,
            "effective_sample_size_is_lag1_heuristic_only": True,
            "top_correlations": top_corr.to_dict(orient="records"),
        },
    }
    SUMMARY_JSON.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")


# ==========================================================
# 12. MAIN
# ==========================================================

def main() -> int:
    df = load_aligned_data()

    desc_df = compute_descriptive_stats(df)
    adf_df = run_adf_diagnostics(df)
    acf_df = compute_autocorrelation_diagnostics(df)
    outlier_sum, outlier_events = detect_outliers(df)
    vol_df = compute_volatility_regimes(df)
    annual_df = compute_annual_trends(df)
    season_df = compute_seasonal_analysis(df)
    corr_df = compute_climate_lag_correlations(df)

    desc_df.to_csv(TABLES_DIR / "descriptive_statistics.csv", index=False)
    adf_df.to_csv(TABLES_DIR / "stationarity_tests.csv", index=False)
    acf_df.to_csv(TABLES_DIR / "autocorrelation_diagnostics.csv", index=False)
    outlier_events.to_csv(TABLES_DIR / "outlier_events.csv", index=False)
    vol_df.to_csv(TABLES_DIR / "volatility_regimes.csv", index=False)
    annual_df.to_csv(TABLES_DIR / "annual_trends.csv", index=False)
    season_df.to_csv(TABLES_DIR / "seasonal_analysis.csv", index=False)
    corr_df.to_csv(TABLES_DIR / "climate_lag_correlations.csv", index=False)

    sig_df = corr_df[
        (corr_df["pearson_fdr_q_circular_shift"] < 0.05)
        | (corr_df["spearman_fdr_q_circular_shift"] < 0.05)
    ].sort_values("spearman_fdr_q_circular_shift")
    sig_df.to_csv(TABLES_DIR / "correlation_significance.csv", index=False)

    generate_charts(df, season_df, corr_df)
    write_report_and_json(df, desc_df, adf_df, acf_df, outlier_sum, vol_df, annual_df, season_df, corr_df)

    logger.info("EDA outputs generated successfully; statistical interpretation remains subject to methodological review.")
    print("\n" + "=" * 75)
    print("COLOMBO EDA REPORT â€” METHODOLOGY REVIEW VERSION")
    print("=" * 75)
    print(REPORT_MD.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
