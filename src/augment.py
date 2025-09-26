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
from rapidfuzz import fuzz
import json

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
    data["confidence_score"] = None

    logs = []

    # Geocode each facility
    print("Geocoding facilities...")
    for idx, row in data.iterrows():
        log_entry = {
            "facility": row.get("facility", ""),
            "query": None,
            "state_match": None,
            "postcode_match": None,
            "place_api_result": None,
            "fuzzy_score": None
        }
        
        # Construct query from available address components
        parts = [
            str(row.get("facility", "")),
            str(row.get("state", "")),
            str(row.get("postcode", "")),
            str(row.get("country", "Australia"))
        ]
        # Remove .0 from postcode if it's float
        if parts[2].endswith(".0"):
            parts[2] = parts[2][:-2]

        query = ", ".join([p for p in parts if p and p.lower() != "nan"])
        log_entry["query"] = query
        if not query.strip(", "):
            logs.append(log_entry)
            continue

        # Make API request
        params = {"address": query, "key": api_key}
        response = requests.get(base_url, params=params)

        # Handle response
        print(f"Geocoding '{query}'...")
        if response.status_code == 200:
            result = response.json()

            if result.get("status") != "OK":
                print(f"Google Maps API error for '{query}': {result.get('status')}, {result.get('error_message', '')}")
                continue
            if result.get("results"):
                try:
                    first_result = result.get("results", [None])[0]

                    state_match = (
                        str(parts[1]).upper() == get_state(first_result).upper()
                        if parts[1] != "nan" and get_state(first_result)
                        else None
                    )
                    log_entry["state_match"] = f"State match for '{row.get('state', '')}' and '{get_state(first_result)}': {state_match}"
                    
                    postcode_match = (
                        str(parts[2]).upper() == get_postal_code(first_result).upper()
                        if parts[2] != "nan" and get_postal_code(first_result)
                        else None
                    )

                    log_entry["postcode_match"] = f"Postcode match for '{parts[2]}' and '{get_postal_code(first_result)}': {postcode_match}"

                    place_id = result["results"][0]["place_id"]
                    details = get_place_details(place_id)
                    log_entry["place_api_result"] = details

                    name_score = fuzzy_match_outputs(str(row.get("facility", "")), details.get("name", ""), state_match, postcode_match)
                    log_entry["fuzzy_score"] = f"Fuzzy match score for '{row.get('facility', '')}' and '{details.get('name', '')}': {name_score}"

                    # Extract lat/lon from the first result
                    location = result["results"][0]["geometry"]["location"]
                    data.at[idx, "lat"] = location["lat"]
                    data.at[idx, "lon"] = location["lng"]
                    data.at[idx, "confidence_score"] = name_score

                except Exception as e:
                    print(f"Error extracting location for '{query}': {e}")
            else:
                print(f"No results for '{query}'")
        else:
            print(f"HTTP error {response.status_code} for '{query}'")

        logs.append(log_entry)
        time.sleep(0.1)

    # Save logs to JSON file
    with open("geocode_log.json", "w") as f:
        json.dump(logs, f, indent=2)
    
    print("Geocoding completed.")   
    return data

def get_place_details(place_id):
    API_KEY = os.getenv("GOOGLE_MAPS_API_KEY")
    url = (
        "https://maps.googleapis.com/maps/api/place/details/json"
        f"?place_id={place_id}"
        "&fields=name,formatted_address,geometry,types"
        f"&key={API_KEY}"
    )
    resp = requests.get(url).json()
    
    if resp.get("status") != "OK":
        return None
    
    result = resp["result"]
    return {
        "name": result.get("name"),
        "formatted_address": result.get("formatted_address"),
        "lat": result["geometry"]["location"]["lat"],
        "lng": result["geometry"]["location"]["lng"],
        "types": result.get("types", [])
    }

def fuzzy_match_outputs(facility_name, result_name, result_state_match, result_postcode_match = None):
    """
    Fuzzy match facility names to improve geocoding accuracy.

    Parameters:
    ----------
    facility_name : str
        The name of the facility to be matched.
    result_name : str
        The name returned by the geocoding API.
    result_state_match : bool
        Whether the state matches between the facility and the result.
    result_postcode_match : bool, optional
        Whether the postcode matches between the facility and the result (default is True).

    Returns:
    -------
    bool
        True if the names are considered a match, False otherwise.
    """
    name_score = fuzz.token_set_ratio(facility_name.lower(), result_name.lower())

    if result_state_match is None and result_postcode_match is None:
        return name_score
    elif result_postcode_match is None and result_state_match:
        name_score *= 0.7
        name_score += 30
    elif result_postcode_match:
        name_score *= 0.5
        name_score += 50
    elif not result_postcode_match or not result_state_match:
        name_score -= 60

    return name_score 

def get_postal_code(result):
    for comp in result.get("address_components", []):
        if "postal_code" in comp.get("types", []):
            return comp["long_name"]
    return None

def get_state(result):
    for comp in result.get("address_components", []):
        if "administrative_area_level_1" in comp.get("types", []):
            return comp.get("short_name")  # 'QLD' instead of 'Queensland'
    return None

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

# Example usage of the functions
df = pd.read_csv("src/facilities.txt")
geocoded_df = geocode_facilities(df)
geocoded_df.to_csv("src/facilities_geocoded_sample.txt", index=False)
# print(fuzzy_match_outputs('Woolworth'.lower(), 'Woolworths Kings Meadows'.lower(), True, True))