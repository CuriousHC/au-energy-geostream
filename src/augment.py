"""
augment.py
===========
Handles "Data Augmentation" via geocoding and geographical transformations.

Functions:
----------
- geocode_facilities(table): Look up coordinates for facility names/addresses using the Google Maps API and return an updated dataset with latitude and longitude.
- geographical_points(table): Convert latitude/longitude columns into a GeoDataFrame with Point geometries.
- union_tables(tables, key_columns, unique): Union multiple tables on specified key columns, ensuring uniqueness based on specified columns.
"""

import requests
import os
import time
import pandas as pd
from dotenv import load_dotenv
import geopandas as gpd
from shapely.geometry import Point, Polygon, MultiPolygon
from geoalchemy2 import Geometry

# Load environment variables
load_dotenv()

def geocode_facilities(table):
    """
    Add latitude/longitude to facilities using the Google Maps API.

    Parameters:
    ----------
    table : pd.DataFrame
        Input DataFrame containing facility information (e.g., name, state, postcode).

    Returns:
    -------
    pd.DataFrame
        DataFrame with added 'lat' and 'lon' columns for latitude and longitude.
    """
    print("Starting geocoding of facilities...")

    data = table.copy()

    # Get API key from environment variable
    api_key = os.getenv("GOOGLE_MAPS_API_KEY")  # Set this in your .env or environment
    base_url = "https://maps.googleapis.com/maps/api/geocode/json"

    data["lat"] = None
    data["lon"] = None

    # Geocode each facility
    print("Geocoding facilities...")
    for idx, row in data.iterrows():
        
        # Construct query from available address components
        parts = [
            str(row.get("facility", "")),
            str(row.get("state", "")),
            str(row.get("postcode", "")),
            str(row.get("country", "Australia"))
        ]
        query = ", ".join([p for p in parts if p and p.lower() != "nan"])
        if not query.strip(", "):
            continue

        # Make API request
        params = {"address": query, "key": api_key}
        response = requests.get(base_url, params=params)

        # Handle response
        if response.status_code == 200:
            result = response.json()
            if result.get("status") != "OK":
                print(f"Google Maps API error for '{query}': {result.get('status')}, {result.get('error_message', '')}")
                continue
            if result.get("results"):
                try:
                    # Extract lat/lon from the first result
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
    print("Geocoding completed.")   
    return data

def geographical_points(table):
    """
    Convert latitude/longitude columns to a GeoDataFrame with Point geometries.

    Parameters:
    ----------
    table (pd.DataFrame):Input DataFrame containing 'lat' and 'lon' columns.

    Returns:
    -------
    gpd.GeoDataFrame:GeoDataFrame with Point geometries in the 'geometry' column.
    """
    gdf = gpd.GeoDataFrame(
                table.copy(),
                geometry=gpd.points_from_xy(table["lon"], table["lat"]),
                crs="EPSG:4326"
            )
    
    return gdf

def union_tables (tables, key_columns, unique):
    """
    Union multiple tables on specified key columns.

    Arguments:
    - tables: List of pandas DataFrames to union.
    - key_columns: Dictionary - keys are final column names, values are lists of possible column names in input tables.
    - unique: List of columns pair that needs to be unique for the final table
    
    Returns:
    -------
    pd.DataFrame: Unioned DataFrame with standardized column names and unique rows.
    """
    print("Unioning tables...")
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
    print(f"Completed unioning tables.")
    return union_table