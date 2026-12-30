from datetime import datetime
from dateutil.relativedelta import relativedelta
import boto3
import json
import os
import requests
from typing import Dict, List


S3_BUCKET = 'chicago-taxi-keriberci'
TAXI_API_URL = 'https://data.cityofchicago.org/api/v3/views/ajtu-isnz/query.json'
WEATHER_API_URL = 'https://archive-api.open-meteo.com/v1/era5'

s3_client = boto3.client('s3')

def _get_data_from_api(url: str, params: Dict = None) -> List[Dict]:
    """
    Retrieves data from the given api with optional parameters

    :param url:     The URL retrieve the data from
    :param params:  Optionally send parameters with the request
    :retrun:        A list of dictionarires containing the data
    """
    print(f"Retrieving data from {url}")
    response = requests.get(url, params=params)
    return response.json()


def get_taxi_data(date_str: str) -> List[Dict]:
    """
    Retrieves taxi data from the given date

    :param date_str:    Date in string format (YYYY-MM-DD)
    :return:            A list of dictionaries containing the taxi data
    """
    print(f"Retrieving data from {date_str}")
    app_token = os.environ["CHICAGO_APP_TOKEN"]
    query = f"?query=SELECT * WHERE trip_start_timestamp >= '{date_str}T00:00:00' AND trip_start_timestamp <= '{date_str}T23:59:59'&pageNumber=1&pageSize=50000&app_token={app_token}"
    return _get_data_from_api(TAXI_API_URL + query)


def get_weather_data(date_str: str) -> List[Dict]:
    """
    Retrieves weather data from the given date

    :param date_str:    Date in string format (YYYY-MM-DD)
    :return:            A list of dictionaries containing the weather data
    """
    print(f"Retrieving weather data from {date_str}")
    params = {
        "latitude": 41.85,
        "longitude": -87.65,
        "start_date": date_str,
        "end_date": date_str,
        "hourly": "temperature_2m,wind_speed_10m,rain,precipitation"
    }
    return _get_data_from_api(WEATHER_API_URL, params)


def upload_to_s3(data: Dict, folder: str, filename: str) -> None:
    """
    Uploads the provided data to S3

    :param data:        The data to be uploaded
    :param folder:      The folder name in S3
    :param filename:    The name of the file to be created in S3
    :raise ValueError:  If the provided data is empty
    :raise RuntieError: If there is an error during the upload
    """

    if not data:
        raise ValueError(f'Data for {filename} is empty! Stopping execution.')

    s3_key = f"raw_data/to_processed/{folder}/{filename}"

    try:
        s3_client.put_object(
            Bucket=S3_BUCKET,
            Key=s3_key,
            Body=json.dumps(data)
        )
        print(f"File {filename} has been uploaded to S3")
    except Exception as e:
        raise RuntimeError(f"Error uploading {filename} to S3: {str(e)}") from e


def lambda_handler(event, context):
    """
    Main lambda function that gets triggered daily
    Steps through the data collection and upload process
    1. Create the date which is today minus 2 months
    2. Get taxi raw data
    3. Get weather data
    4. upload to S3
    """

    date_str = (datetime.now() - relativedelta(months=2)).strftime("%Y-%m-%d")

    taxi_data = get_taxi_data(date_str)
    weather_data = get_weather_data(date_str)

    upload_to_s3(taxi_data, 'taxi', f'taxi_data_{date_str}.json')
    upload_to_s3(weather_data, 'weather', f'weather_data_{date_str}.json')

    