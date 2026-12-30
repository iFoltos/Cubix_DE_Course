from  io import StringIO
import json
from typing import Dict, List

import pandas as pd


def read_file_from_s3(s3, bucket: str, key: str, file_format: str = "csv"):
    """
    Read a file from S3 and return as a pandas DataFrame or json object

    :param s3       S3 Client
    :param bucket:  Name of the S3 Bucket where the file is stored
    :param key:     Path within S3 bucket
    :param file_format: "json" or "csv"
    """

    response = s3.get_object(Bucket = bucket, Key = key)
    content = response['Body'].read().decode('utf-8')


    if file_format == 'csv':
        return pd.read_csv(StringIO(content))
    elif file_format == 'json':
        return json.loads(content)
    else:
        raise ValueError("Unsupported file format, use 'csv' or  'json'")


def transform_weather(data: Dict) -> pd.DataFrame:
    """
    Select and transform the weather data into a DataFrame.

    :param weather_data: Dictionary containing the weather data.
    :return: DataFrame with the transformed weather data.
    """
    
    weather_data = {
    "datetime": data['hourly']['time'],
    "temperature": data['hourly']['temperature_2m'],
    "wind_speed": data['hourly']['wind_speed_10m'],
    "rain": data['hourly']['rain'],
    "precipitation": data['hourly']['precipitation']
}

    weather_df = pd.DataFrame(weather_data)
    weather_df["datetime"] = pd.to_datetime(weather_df["datetime"])
        
    return weather_df

def transform_taxi_trips(raw_taxi_data: List[Dict]) -> pd.DataFrame:
    """
    Perform transformations on the taxi data.

    1. drop selected columns
    2. drop NULL values across all columns
    3. rename columns
    4. create datetime_for_weather helper column (for dim_weather join)

    :param raw_taxi_trips:  the df holding the daily taxi trips
    :return:                the transformed df
    """

    taxi_trips = pd.DataFrame(raw_taxi_data)

    taxi_trips = (
        taxi_trips
        .drop(columns=[
            'pickup_census_tract', 'dropoff_census_tract',
            'pickup_centroid_location', 'dropoff_centroid_location',
        ])
        .dropna()
        .rename(columns={
            'pickup_community_area': 'pickup_community_area_id',
            'dropoff_community_area': 'dropoff_community_area_id',
        })
    )

    taxi_trips['trip_start_timestamp'] = pd.to_datetime(taxi_trips['trip_start_timestamp'])
    taxi_trips['datetime_for_weather'] = taxi_trips['trip_start_timestamp'].dt.floor('h')  # lefelé kerekítés

    return taxi_trips

def update_dim_table(taxi_trips: pd.DataFrame, dim_df: pd.DataFrame, value_col: str) -> pd.DataFrame:
    """
    Extend the dimension DataFrame with new values if there are any.

    :param taxi_trips:  DataFrame with the daily taxi trips.
    :param dim_df:      DataFrame with the dimension data (company, payment_type).
    :param value_col:   Name of the column in dimension DataFrame containing the values.
    :return:            The updated dimension data, if new values are in the taxi data, they will be loaded to it.
    """

    id_col = value_col + '_id'

    todays_dim_data = pd.DataFrame(taxi_trips[value_col].unique(), columns=[value_col])
    new_dim_data = todays_dim_data[~todays_dim_data[value_col].isin(dim_df[value_col])].copy()

    if not new_dim_data.empty:
        max_id = int(dim_df[id_col].max()) if not dim_df.empty else 0
        new_dim_data[id_col] = range(max_id + 1, max_id + 1 + len(new_dim_data))
        new_dim_data = new_dim_data[[id_col, value_col]]
        dim_df = pd.concat([dim_df, new_dim_data], ignore_index=True)

    return dim_df


def update_fact_taxi_trips_with_dim_data(taxi_trips: pd.DataFrame, dim_payment_type: pd.DataFrame, dim_company: pd.DataFrame) -> pd.DataFrame:
    """
    Update the fact table with the latest dimension IDs.

    :param taxi_trips: DataFrame with the daily taxi trips.
    :param dim_payment_type: DataFrame with the payment type dimension data.
    :param dim_company: DataFrame with the company dimension data.
    :return: The updated fact table with the correct dimension IDs.
    """
    fact_taxi_trips = taxi_trips.merge(dim_payment_type, on='payment_type')
    fact_taxi_trips = fact_taxi_trips.merge(dim_company, on='company')
    fact_taxi_trips = fact_taxi_trips.drop(columns=['payment_type', 'company'])
    
    return fact_taxi_trips

def _upload_dataframe_to_s3(s3, bucket: str, dataframe: pd.DataFrame, path: str):

    buffer = StringIO()
    dataframe.to_csv(buffer, index=False)
    df_content = buffer.getvalue()
    s3.put_object(Bucket=bucket, Key=path, Body=df_content)
    print('Uploaded dataframe to S3.')


def upload_dim_s3(
    s3, 
    bucket: str, 
    dim_type: str, 
    dataframe: pd.DataFrame
):
    """
    Uploads a dimension table (company or payment_type) to S3.
    Copies the previous version before overwriting the current one.

    :param s3:         S3 client.
    :param bucket:     Name of the S3 bucket.
    :param dim_type:  Name of the dimension (e.g., "company" or "payment_type").
    :param dataframe:  DataFrame to upload.
    :raises ValueError: Raises ValueError when file_type is not "company" or "payment_type"
    """
    
    if not dim_type in ["company", "payment_type"]:
        raise ValueError("dim_type must be 'company' or 'payment_type'")

    current_file_path = f'transformed_data/dim_{dim_type}/dim_{dim_type}.csv'
    previous_version_file_path = f'transformed_data/dimension_table_previous_versions/dim_{dim_type}.csv'
    
    s3.copy_object(
        Bucket = bucket,
        CopySource = {'Bucket': bucket, 'Key': current_file_path},
        Key = previous_version_file_path
    )
    print(f'Copied existing version of {dim_type} to previous version folder.')

    _upload_dataframe_to_s3(s3, bucket, dataframe, path = current_file_path)


def _move_file_on_s3(
    s3,
    bucket: str,
    source_key: str,
    target_key: str
):
    """ Move aa file within S3 by copyng it to a new location and deleting the original. """
    s3.copy_object(
        Bucket=bucket,
        CopySource={'Bucket': bucket, 'Key': source_key},
        Key=target_key
    )
    s3.delete_object(Bucket=bucket, Key=source_key)
    print(f'Archived raw data.')


def upload_and_archive_on_s3(
    s3,
    dataframe: pd.DataFrame,
    bucket: str,
    file_type: str
):
    """
    Uploads a transformed dataset to S3 and archives the corresponding raw file.

    Workflow:
    1. Uploads the transformed DataFrame to its transformed folder with a date-based filename.
    2. Moves the original raw file from to_processed to processed.

    :param s3:          S3 client.
    :param dataframe:   Transformed DataFrame to upload.
    :param bucket:      S3 bucket name.
    :param file_type:   Type of data: "taxi" or "weather".
    """
    match file_type:
        case "taxi":
            formatted_date = dataframe["datetime_for_weather"].dt.strftime("%Y-%m-%d").iloc[0]
            transformed_key = f"transformed_data/fact_taxi_trips/taxi_{formatted_date}.csv"
        case "weather":
            formatted_date = dataframe["datetime"].dt.strftime("%Y-%m-%d").iloc[0]
            transformed_key = f"transformed_data/dim_weather/weather_{formatted_date}.csv"
        case _:
            raise ValueError("file_type must be 'taxi' or 'weather'")

    # 1. Upload transformed data
    _upload_dataframe_to_s3(s3, bucket, dataframe, transformed_key)

    # 2. Move raw files to archive
    source_key = f'raw_data/to_processed/{file_type}/{file_type}_data_{formatted_date}.json'
    target_key = f'raw_data/processed/{file_type}/{file_type}_data_{formatted_date}.json'
    
    _move_file_on_s3(s3, bucket, source_key, target_key)
