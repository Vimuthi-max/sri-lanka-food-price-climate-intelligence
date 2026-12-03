
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


# ============================================================
# 1. PROJECT CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]

RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
LOGS_DIR = BASE_DIR / "logs"
META_DIR = BASE_DIR / "metadata"

for folder in [RAW_DIR, PROCESSED_DIR, LOGS_DIR, META_DIR]:
    folder.mkdir(parents=True, exist_ok=True)


# ============================================================
# 2. EXTRACTION CONFIGURATION
# ============================================================

LOCATION = "Batticaloa"

LATITUDE = 7.7170
LONGITUDE = 81.7000

START_DATE = "20070101"
END_DATE = "20261101"

PARAMETERS = [
    "T2M",
    "T2M_MAX",
    "T2M_MIN",
    "PRECTOTCORR",
    "RH2M"
]

API_URL = (
    "https://power.larc.nasa.gov/"
    "api/temporal/daily/point"
)


# ============================================================
# 3. LOGGING CONFIGURATION
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(
            LOGS_DIR / "nasa_power_extraction.log",
            encoding="utf-8"
        ),
        logging.StreamHandler()
    ],
    force=True
)

logger = logging.getLogger(__name__)


# ============================================================
# 4. HTTP SESSION WITH RETRY
# ============================================================

def create_session():

    retry_strategy = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"]
    )

    adapter = HTTPAdapter(max_retries=retry_strategy)

    session = requests.Session()

    session.mount("https://", adapter)

    return session


# ============================================================
# 5. NASA POWER DATA EXTRACTION
# ============================================================

def fetch_nasa_data():

    logger.info("Starting NASA POWER extraction")

    params = {
        "parameters": ",".join(PARAMETERS),
        "community": "AG",
        "longitude": LONGITUDE,
        "latitude": LATITUDE,
        "start": START_DATE,
        "end": END_DATE,
        "format": "JSON",
        "time-standard": "UTC"
    }

    session = create_session()

    try:

        logger.info(
            "Requesting data for %s (%s, %s)",
            LOCATION,
            LATITUDE,
            LONGITUDE
        )

        response = session.get(
            API_URL,
            params=params,
            timeout=120
        )

        response.raise_for_status()

        raw_json = response.json()

        logger.info("NASA API response received successfully")

        # ----------------------------------------------------
        # 6. SAVE ORIGINAL RAW JSON
        # ----------------------------------------------------

        raw_path = (
            RAW_DIR /
            f"{LOCATION.lower()}_raw_{START_DATE}_{END_DATE}.json"
        )

        with open(raw_path, "w", encoding="utf-8") as file:

            json.dump(
                raw_json,
                file,
                indent=2,
                ensure_ascii=False
            )

        logger.info("Raw JSON saved: %s", raw_path)

        # ----------------------------------------------------
        # 7. VALIDATE API RESPONSE STRUCTURE
        # ----------------------------------------------------

        try:

            parameter_data = raw_json["properties"]["parameter"]

        except (KeyError, TypeError) as error:

            raise ValueError(
                "NASA API response does not contain expected parameter data"
            ) from error

        missing_parameters = [
            parameter
            for parameter in PARAMETERS
            if parameter not in parameter_data
        ]

        if missing_parameters:

            raise ValueError(
                f"Missing API parameters: {missing_parameters}"
            )

        # ----------------------------------------------------
        # 8. CONVERT JSON TO DATAFRAME
        # ----------------------------------------------------

        df = pd.DataFrame(parameter_data)

        df.index.name = "date_str"

        df = df.reset_index()

        df["date"] = pd.to_datetime(
            df["date_str"],
            format="%Y%m%d",
            errors="raise"
        )

        # ----------------------------------------------------
        # 9. ADD LOCATION INFORMATION
        # ----------------------------------------------------

        df["location"] = LOCATION

        df["latitude"] = LATITUDE

        df["longitude"] = LONGITUDE

        # ----------------------------------------------------
        # 10. SELECT AND ORDER COLUMNS
        # ----------------------------------------------------

        columns = [
            "date",
            "location",
            "latitude",
            "longitude"
        ] + PARAMETERS

        df = df[columns]

        # ----------------------------------------------------
        # 11. DATA TYPE VALIDATION
        # ----------------------------------------------------

        for parameter in PARAMETERS:

            df[parameter] = pd.to_numeric(
                df[parameter],
                errors="coerce"
            )

        # ----------------------------------------------------
        # 12. HANDLE NASA MISSING VALUE SENTINEL
        # ----------------------------------------------------

        df[PARAMETERS] = df[PARAMETERS].replace(
            -999,
            float("nan")
        )

        # ----------------------------------------------------
        # 13. SORT DATA
        # ----------------------------------------------------

        df = df.sort_values(
            by=["date", "location"]
        ).reset_index(drop=True)

        # ----------------------------------------------------
        # 14. DATA QUALITY CHECKS
        # ----------------------------------------------------

        total_rows = len(df)

        duplicate_count = int(
            df.duplicated(
                subset=["date", "location"]
            ).sum()
        )

        missing_counts = {
            column: int(df[column].isna().sum())
            for column in PARAMETERS
        }

        missing_percentage = {
            column: round(
                (count / total_rows) * 100, 2
            ) if total_rows else 0
            for column, count in missing_counts.items()
        }

        expected_dates = set(
            pd.date_range(
                start=pd.to_datetime(START_DATE),
                end=pd.to_datetime(END_DATE),
                freq="D"
            )
        )

        actual_dates = set(df["date"])

        missing_dates = len(
            expected_dates - actual_dates
        )

        # ----------------------------------------------------
        # 15. SAVE PROCESSED CSV
        # ----------------------------------------------------

        processed_path = (
            PROCESSED_DIR /
            f"{LOCATION.lower()}_processed_{START_DATE}_{END_DATE}.csv"
        )

        df.to_csv(
            processed_path,
            index=False,
            date_format="%Y-%m-%d"
        )

        logger.info(
            "Processed CSV saved: %s",
            processed_path
        )

        # ----------------------------------------------------
        # 16. EXTRACTION METADATA
        # ----------------------------------------------------

        grid_coordinates = (
            raw_json.get("geometry", {}).get("coordinates", [])
        )

        metadata = {

            "source": "NASA POWER API",

            "location": LOCATION,

            "requested_coordinates": {
                "latitude": LATITUDE,
                "longitude": LONGITUDE
            },

            "nasa_grid_coordinates": grid_coordinates,

            "request": {
                "start_date": START_DATE,
                "end_date": END_DATE,
                "parameters": PARAMETERS,
                "community": "AG",
                "time_standard": "UTC"
            },

            "actual_date_range": {
                "start": str(df["date"].min().date()),
                "end": str(df["date"].max().date())
            },

            "data_quality": {
                "total_records": total_rows,
                "expected_calendar_days": len(expected_dates),
                "missing_dates": missing_dates,
                "duplicate_records": duplicate_count,
                "missing_values": missing_counts,
                "missing_percentage": missing_percentage
            },

            "data_types": {
                column: str(dtype)
                for column, dtype in df.dtypes.items()
            },

            "api_metadata": {
                "header": raw_json.get("header", {}),
                "parameters": raw_json.get("parameters", {}),
                "messages": raw_json.get("messages", [])
            },

            "extracted_at_utc": datetime.now(
                timezone.utc
            ).isoformat()

        }

        meta_path = META_DIR / "batticaloa_metadata.json"

        with open(meta_path, "w", encoding="utf-8") as file:

            json.dump(
                metadata,
                file,
                indent=2,
                ensure_ascii=False
            )

        # ----------------------------------------------------
        # 17. EXTRACTION SUMMARY
        # ----------------------------------------------------

        print("\n" + "=" * 55)

        print("NASA POWER EXTRACTION SUMMARY")

        print("=" * 55)

        print(f"Location       : {LOCATION}")

        print(f"Total Rows     : {total_rows}")

        print(f"Total Columns  : {len(df.columns)}")

        print(
            f"Date Range     : "
            f"{metadata['actual_date_range']['start']} "
            f"to {metadata['actual_date_range']['end']}"
        )

        print(f"Missing Dates  : {missing_dates}")

        print(f"Duplicates     : {duplicate_count}")

        print("\nMissing Values:")

        for column, count in missing_counts.items():

            print(
                f"{column}: {count} "
                f"({missing_percentage[column]}%)"
            )

        print("\nColumns:")

        print(df.columns.tolist())

        print("\nOutput Files:")

        print(f"Raw JSON      : {raw_path}")

        print(f"Processed CSV : {processed_path}")

        print(f"Metadata      : {meta_path}")

        print("=" * 55)

        logger.info("NASA POWER extraction completed")

        return df

    except requests.exceptions.RequestException:

        logger.exception("NASA API request failed")

        raise

    except (ValueError, KeyError, TypeError):

        logger.exception("Data extraction or validation failed")

        raise

    except Exception:

        logger.exception("Unexpected extraction error")

        raise

    finally:

        session.close()


# ============================================================
# 18. MAIN EXECUTION
# ============================================================

if __name__ == "__main__":

    fetch_nasa_data()
