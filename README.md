# Chicago Taxi Data Pipeline

A data engineering course project (Cubix) that collects daily Chicago taxi trips and hourly weather data, stores them in AWS S3, transforms them into a star schema and analyses how rain relates to taxi traffic.

## How it works

```mermaid
flowchart LR
    A[Chicago Data Portal<br/>taxi trips] --> C[Extract Lambda]
    B[Open-Meteo<br/>hourly weather] --> C
    C --> D[(S3<br/>raw_data/to_processed)]
    D --> E[Transform Lambda]
    E --> F[(S3<br/>transformed_data)]
    E --> G[(S3<br/>raw_data/processed)]
    F --> H[Data model, EDA<br/>and SQL]
```

1. **Extract:** `lambda_extract.py` downloads one day of taxi and weather data and saves it to S3 as JSON. It is meant to run daily and requests the day two months before the current date.
2. **Transform and load:** `lambda_function.py` cleans the raw files, adds new companies and payment types to the dimension tables, replaces names with IDs in the fact table and writes the results to S3 as CSV. Processed raw files are moved to an archive folder, and the previous version of the company and payment type tables is kept.
3. **Analyse:** `08_create_datamodel.ipynb` joins the tables and compares rainy and dry days.

## Data sources

| Source | Content |
|---|---|
| [Chicago Data Portal](https://data.cityofchicago.org/) (dataset `ajtu-isnz`) | Taxi trips: time, distance, fare, tips, company, payment type, pickup and dropoff area |
| [Open-Meteo archive API](https://open-meteo.com/) | Hourly temperature, wind speed, rain and precipitation in Chicago |
| [Wikipedia](https://en.wikipedia.org/wiki/Community_areas_of_Chicago) | Names and codes of the 77 Chicago community areas |

## Data model

`fact_taxi_trips` holds one row per trip and connects to these dimensions:

| Dimension | Joined on | Content |
|---|---|---|
| `dim_weather` | `datetime_for_weather` = `datetime` (trip start rounded down to the hour) | Hourly weather |
| `dim_date` | Date of `trip_start_timestamp` = `date` | Calendar from 2025 to 2030, with weekend flag |
| `dim_community_areas` | Pickup and dropoff area ID = `area_code` | Community area names |
| `dim_company` | `company_id` | Taxi companies |
| `dim_payment_type` | `payment_type_id` | Payment types |

## Files

Everything is in `AWS/src/notebooks`.

| File | Purpose |
|---|---|
| `01_json_scraping.ipynb` | First request to the taxi API |
| `02_web_scraping.ipynb` | Scrapes the community areas from Wikipedia |
| `03_get_taxi_data.ipynb` | Downloads one day of taxi trips |
| `04_get_weather_data.ipynb` | Downloads one day of weather data |
| `05_date_dimensions.ipynb` | Builds the date dimension |
| `06_taxi_data_mapping.ipynb` | Explores and cleans the taxi data, creates the company and payment type dimensions |
| `07_transform_load.ipynb` | Develops the transformation functions used in the Lambda |
| `08_create_datamodel.ipynb` | Joins the tables from S3 and contains the EDA charts |
| `lambda_extract.py` | Extract Lambda |
| `lambda_function.py`, `functions.py`, `configs.py` | Transform Lambda, its helper functions and S3 paths |
| `*.csv` | Initial versions of the dimension tables |

## Results

The analysis covers 442,062 trips over 24 days (6–29 October 2026). All 8 rainy days were weekdays, so they are compared with the 10 dry weekdays.

| Average per weekday | Dry | Rainy | Difference |
|---|---|---|---|
| Trips | 20,096 | 19,409 | −3% |
| Revenue | $577,109 | $540,847 | −6% |
| Miles | 118,876 | 113,315 | −5% |

- The busiest day was 8 October, with 21,956 trips.
- The highest revenue was on 21 October, about $647,000.
- Rainy days had fewer trips from Monday to Thursday, but more on Fridays.

The sample is small and several rainy days had very little rain, so these numbers show a pattern in this period, not a proven effect of rain.

### Rainy vs. dry weekdays

![Average trips, revenue and miles on dry and rainy weekdays](images/weekday_averages.png)

![Average number of trips by day of the week on dry and rainy days](images/trips_by_weekday.png)

![Average number of trips by hour on dry and rainy weekdays](images/trips_by_hour.png)

![Average total, distance, duration and tip per trip on dry and rainy weekdays](images/averages_per_trip.png)

### Busiest days

![Top 10 days by number of trips](images/top_days_trips.png)

![Top 10 days by revenue](images/top_days_revenue.png)

![Top 10 days by miles travelled](images/top_days_miles.png)

## Setup

The project uses Python 3.14.

```bash
python -m venv .venv
source .venv/bin/activate
pip install pandas boto3 requests beautifulsoup4 python-dotenv python-dateutil seaborn ipykernel
```

Create a `.env` file in `AWS/src/notebooks` and never commit it:

```
CHICAGO_APP_TOKEN=...
AWS_ACCESS_KEY=...
AWS_SECRET_KEY=...
```
