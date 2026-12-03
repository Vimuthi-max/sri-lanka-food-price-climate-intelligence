# Sri Lanka Food Price & Climate Intelligence Platform

## Project Overview

This research project aims to develop an integrated data engineering and analytics platform to study food price dynamics and climate variables in Sri Lanka.

The research will investigate whether climate-related features provide additional predictive value for food price forecasting beyond historical prices and seasonal patterns.

The final research scope is subject to data suitability assessment and university project requirements.

## Research Objectives

- Collect and assess Sri Lankan food price data.
- Extract climate data using NASA POWER.
- Perform data quality checks.
- Integrate food price and climate datasets.
- Develop baseline forecasting models.
- Evaluate climate-enhanced forecasting models.
- Compare model performance using time-based validation.

## Data Sources

### World Bank

Sri Lanka monthly food price estimates.

### NASA POWER

Daily climate data extracted through the NASA POWER API.

Current climate parameters:

- T2M
- T2M_MAX
- T2M_MIN
- PRECTOTCORR
- RH2M

## Technology Stack

- Python
- Pandas
- Requests
- Git
- GitHub
- PostgreSQL (planned)
- Power BI (planned)

## Project Structure

`	ext
NASA_POWER/
│
├── phase_01/
│   ├── scripts/
│   ├── data/
│   │   ├── raw/
│   │   └── processed/
│   ├── logs/
│   └── metadata/
│
├── .gitignore
├── requirements.txt
└── README.md
`

## Current Development Status

| Component | Status |
|---|---|
| World Bank dataset collection | Completed |
| NASA POWER Batticaloa extraction | Completed |
| Initial climate data validation | Completed |
| Market coordinate audit | Pending |
| Multi-location extraction | Pending |
| Data integration | Pending |
| Forecasting models | Pending |

## Engineering Workflow

This project follows structured data engineering practices:

- Git version control.
- Feature-based development.
- Meaningful commit messages.
- Data validation and testing.
- Documentation and code reviews.
- Reproducible data extraction.

## Research Limitations

NASA POWER provides gridded climate data.
These values should not be interpreted as direct measurements from local weather stations.

The predictive value of climate variables will be evaluated empirically. No improvement in forecasting performance is assumed in advance.
