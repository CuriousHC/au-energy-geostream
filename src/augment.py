"""
augment.py
===========
Handles "Data Augmentation" via geocoding.

Original Assignment Statement:
--------------------------------
"Augment your integrated dataset about large-scale power stations with their geo-location 
by programmatically querying the geographic coordinates using a public geocoding API 
(such as Google Maps or OpenStreetMap/Nominatim). Document methods and API usage."
[COMP5339_2025s2_Assignment1.pdf]

Functions here:
---------------
- geocode_facilities(): look up coordinates for facility names/addresses and return updated dataset.
"""

import requests
import os
import time
import pandas as pd
from dotenv import load_dotenv
import geopandas as gpd
from shapely.geometry import Point, Polygon, MultiPolygon
from geoalchemy2 import Geometry, WKTElement

# Load environment variables
load_dotenv()

def geocode_facilities(data):
    """
    Add latitude/longitude using Nominatim API.
    """
    # user_agent = os.getenv("NOMINATIM_USER_AGENT", "comp5339")
    # headers = {"User-Agent": user_agent}
    # base_url = "https://nominatim.openstreetmap.org/search"

    # data["lat"] = None
    # data["lon"] = None

    # for idx, row in data.iterrows():
    #     # Combine parts
    #     parts = [
    #         str(row.get("power_station_name_clean", row.get("project_name", row.get("facility_name_clean", "")))),
    #         str(row.get("state", "")),
    #         str(row.get("postcode", "")),
    #         str(row.get("country", "Australia")) 
    #     ]
    #     query = ", ".join([p for p in parts if p and p.lower() != "nan"])
    #     if not query.strip(", "):
    #         continue

    #     #Get the response from the API
    #     params = {"q": query, "format": "json", "limit": 1}
    #     response = requests.get(base_url, headers=headers, params=params)

    #     if response.status_code == 200:
    #         print(f"Geocoding '{query}'")
    #         result = response.json()
    #         if result:
    #             try:
    #                 lat = float(result[0]["lat"])
    #                 lon = float(result[0]["lon"])
    #                 data.at[idx, "lat"] = lat
    #                 data.at[idx, "lon"] = lon
    #             except Exception:
    #                 pass

    #     # Only allow 1 request per second
    #     time.sleep(1) 

    api_key = os.getenv("GOOGLE_MAPS_API_KEY")  # Set this in your .env or environment
    base_url = "https://maps.googleapis.com/maps/api/geocode/json"

    data["lat"] = None
    data["lon"] = None

    print("Geocoding facilities...")
    for idx, row in data.iterrows():
        parts = [
            str(row.get("facility", "")),
            str(row.get("state", "")),
            str(row.get("postcode", "")),
            str(row.get("country", "Australia"))
        ]
        query = ", ".join([p for p in parts if p and p.lower() != "nan"])
        if not query.strip(", "):
            continue

        params = {"address": query, "key": api_key}
        response = requests.get(base_url, params=params)

        if response.status_code == 200:
            print(f"Geocoding '{query}'")
            result = response.json()
            if result.get("status") != "OK":
                print(f"Google Maps API error for '{query}': {result.get('status')}, {result.get('error_message', '')}")
                continue
            if result.get("results"):
                try:
                    location = result["results"][0]["geometry"]["location"]
                    data.at[idx, "lat"] = location["lat"]
                    data.at[idx, "lon"] = location["lng"]
                except Exception as e:
                    print(f"Error extracting location for '{query}': {e}")
            else:
                print(f"No results for '{query}'")
        else:
            print(f"HTTP error {response.status_code} for '{query}'")

        time.sleep(0.1) 

    return data

def geographical_points(table):
    '''
    Convert lat/lon columns to a GeoDataFrame with Point geometries.
    '''
    gdf = table.copy()
    gdf['geom'] = gpd.points_from_xy(table['lon'], table['lat'])
    
    # Apply WKT conversion for PostGIS
    srid = 4326 # WGS84
    gdf['geom'] = gdf['geom'].apply(lambda x: WKTElement(x.wkt, srid=srid))

    return gdf



def union_tables (tables, key_columns, unique):
    '''
    Union multiple tables on specified key columns.

    Arguments:
    - tables: List of pandas DataFrames to union.
    - key_columns: Dictionary - keys are final column names, values are lists of possible column names in input tables.
    - unique: List of columns pair that needs to be unique for the final table
     '''
    renamed_tables = []

    for table in tables:
        renamed_table = table.rename(columns={old: new for new, olds in key_columns.items() for old in olds if old in table.columns})
        renamed_tables.append(renamed_table)

    # Union all tables
    union_table = pd.concat(renamed_tables, ignore_index=True)

    # Remove duplicates based on the unique columns if provided
    if unique:
        if "reporting_year_end" in union_table.columns:
            union_table = union_table.sort_values("reporting_year_end", ascending=False)
        # This keeps the most recent entry based on reporting_year_end
        union_table = union_table.drop_duplicates(subset=unique, keep ='first') 

    # Keep only the columns specified in key_columns (in the order of the keys)
    final_columns = list(key_columns.keys())
    union_table = union_table[final_columns]

    # Add an index column at the beginning
    union_table.insert(0, 'facility_id', range(1, len(union_table) + 1))

    return union_table


# Example use case:
# use data/cleaned/cer/cer_renewable_registry_cleaned.csv as input

if __name__ == "__main__":

    # # Load cleaned CER renewable registry data
    # input_file = "data/cleaned/renewables/renewables_approved_cleaned.csv"
    # # input_file = "data/cleaned/renewables/renewables_committed_cleaned.csv"
    # # input_file = "data/cleaned/renewables/renewables_probable_cleaned.csv"
    # df = pd.read_csv(input_file)

    # # Geocode facilities
    # df_geocoded = geocode_facilities(df[:5])

    # # Save the augmented dataset
    # output_file = "data/cleaned/renewables/renewables_approved_cleaned_geocoded.csv"
    # # output_file = "data/cleaned/renewables/renewables_committed_cleaned_geocoded.csv"
    # # output_file = "data/cleaned/renewables/renewables_probable_cleaned_geocoded.csv"
    # df_geocoded.to_csv(output_file, index=False)
    # print(f"Geocoded data saved to {output_file}")

# # Example use case for union

    # # Load cleaned CER renewable registry data
    # input_file = "data/cleaned/nger/nger_emissions_generation_cleaned.csv"
    # input_file2 = "data/cleaned/renewables/renewables_committed_cleaned.csv"
    # input_file3 = "data/cleaned/renewables/renewables_approved_cleaned.csv"
    # input_file4 = "data/cleaned/renewables/renewables_probable_cleaned.csv"
    # df1 = pd.read_csv(input_file)
    # df2 = pd.read_csv(input_file2)
    # df3 = pd.read_csv(input_file3)
    # df4 = pd.read_csv(input_file4)

    # # Save the augmented dataset
    # output_file = "data/cleaned/nger/union.csv"
    # tables = [df1, df2, df3, df4]
    # key_columns = {"facility": ["power_station_name_clean", "project_name", "facility_name_clean"],
    #             "state": ["state"],
    #             "postcode": ["postcode"],
    #             "fuel_source": ["fuel_source_s", "fuel_source", "primary_fuel"]}
    # union_table = union_tables(tables, key_columns, unique = ["facility", "state"])

    # geocoded_table = geocode_facilities(union_table)
    ## geocoded_table.drop(columns=["postcode"], inplace=True)
    # geocoded_table.to_csv(output_file, index=False)

# # Example of geographical points
    # input_file = "src/union.csv"
    # output_file = "src/union_geographical_points.csv"
    # union_table = pd.read_csv(input_file)
    # geo_table = geographical_points(union_table)

    # print(geo_table.head(20))

