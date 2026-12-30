import boto3
import json

import pandas as pd

from configs import(BUCKET, RAW_WEATHER_FOLDER, RAW_TAXI_FOLDER, DIM_PAYMENT_TYPE_FILE_PATH, DIM_COMPANY_FILE_PATH)
from functions import(read_file_from_s3, transform_weather, transform_taxi_trips,update_dim_table, update_fact_taxi_trips_with_dim_data, _upload_dataframe_to_s3, upload_dim_s3, upload_and_archive_on_s3)

def process_taxi_data(s3, dim_payment_type, dim_company):
    """
    Process and transformed daily Taxi data.

    1. Download raw taxi data.
    2. Read and transforming
    3. Update the Payment Type and Company tables
    4. Update Taxi data with payment type and company ids
    5. Upload the Payment Type and Company to S3.
    6. Upload and Archive Taxi data

    :param s3:                  boto3 client for s3
    :param dim_payment_type:    Payment Type Dimension table
    :param dim_company:         Company Dimensions tables
    """
    for file in s3.list_objects(Bucket = BUCKET, Prefix = RAW_TAXI_FOLDER)['Contents']:
        taxi_key = file['Key']
        taxi_raw_file_name = file['Key'].split('/')[-1]

        if taxi_raw_file_name.split('.')[-1] == 'json':
            taxi_raw_content = read_file_from_s3(s3, BUCKET, taxi_key, "json")

            fact_taxi_trips = transform_taxi_trips(taxi_raw_content)

            dim_payment_type_updated = update_dim_table(fact_taxi_trips, dim_payment_type, "payment_type")
            dim_company_updated = update_dim_table(fact_taxi_trips, dim_company, "company")

            fact_taxi_trips_updated = update_fact_taxi_trips_with_dim_data(fact_taxi_trips, dim_payment_type_updated, dim_company_updated)

            upload_dim_s3(s3, BUCKET, "payment_type", dim_payment_type_updated)
            upload_dim_s3(s3, BUCKET, "company", dim_company_updated)

            upload_and_archive_on_s3(s3, fact_taxi_trips_updated, BUCKET, "taxi")


def process_weather_data(s3):
    """
    Process and transform daily weather data

    1. Download the raw Weather data
    2. Read and transform it
    3. Upload and archive transformed data to S3
    """
    for file in s3.list_objects(Bucket = BUCKET, Prefix = RAW_WEATHER_FOLDER)['Contents']:
        weather_key = file['Key']
        weather_raw_file_name = file['Key'].split('/')[-1]

        if weather_raw_file_name.split('.')[-1] == 'json':

            weather_raw_content = read_file_from_s3(s3, BUCKET, weather_key, "json")
            dim_weather = transform_weather(weather_raw_content)

            upload_and_archive_on_s3(s3, dim_weather, BUCKET, "weather")


def lambda_handler(event, context):
    s3 = boto3.client('s3')

    dim_payment_type = read_file_from_s3(s3, BUCKET, DIM_PAYMENT_TYPE_FILE_PATH, "csv")
    dim_company = read_file_from_s3(s3, BUCKET, DIM_COMPANY_FILE_PATH, "csv")

    process_taxi_data(s3, dim_payment_type, dim_company)
    process_weather_data(s3)

    print('All files have been processed.')

