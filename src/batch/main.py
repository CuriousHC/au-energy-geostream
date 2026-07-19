"""
main.py
========
Orchestrator / entry point for COMP5339 Assignment 1.

Pipeline Steps:
----------------------
- Call acquisition.py → fetch datasets (CER, ABS, Renewable stations)
- Call cleaning.py → clean + integrate datasets
- Call transformation.py → prepare schema-ready data + generate schema 
- Call augment.py → add geolocation via Google Maps API
- Call db.py → create schema and load into PostgreSQL with PostGIS
- Call visualisation.py → generate plots and maps for analysis
"""

import os
import sys
from pathlib import Path

# Make `src/` importable (for the shared `common` package) and run relative
# data paths from the repository root, regardless of the caller's CWD.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.chdir(Path(__file__).resolve().parents[2])

from common.config import ENABLE_GOOGLE_MAPS_API
from acquisition import fetch_all
from cleaning import clean_datasets
from transformation import transform_nger, transform_renewables, transform_abs
from augment import geocode_facilities, geographical_points, union_tables
from db import init_db, load_data
import pandas as pd
from visualisation import electricity_generation_per_state_trend, emission_generation_per_state_trend, geospatial_distribution_fuel_type

def run_pipeline():

    # 1. Fetch raw datasets
    fetch_all()

    # 2. Clean datasets
    abs, nger, renew_approved, renew_committed, renew_probable = clean_datasets()

    # Directly load the cleaned data into the database (without schema transformation)
    load_data(abs, "cleaned_abs", cleaned=True)
    load_data(nger, "cleaned_nger", cleaned=True)
    load_data(renew_approved, "cleaned_renew_approved", cleaned=True)
    load_data(renew_committed, "cleaned_renew_committed", cleaned=True)   
    load_data(renew_probable, "cleaned_renew_probable", cleaned=True)

    # 3. Unioning facilities table and geocoding for all unique facilities
    # [Note: This step requires a Google Maps API key set in the environment variable `GOOGLE_API_KEY`]
    
    # Check if the API key is provided (defaults to "FALSE" via shared config)
    enable_google_api_key = ENABLE_GOOGLE_MAPS_API

    # Option 1: Using live geocoding (may hit API limits)
    if enable_google_api_key.upper() == "TRUE":
        print("Using Google Maps API for geocoding.")
        facilities = union_tables([nger, renew_approved, renew_committed, renew_probable],
                                key_columns = {"facility": ["power_station_name", "project_name", "facility_name"],
                                                "state": ["state"],
                                                "postcode": ["postcode"],
                                                "fuel_source": ["fuel_source_s", "fuel_source", "primary_fuel"]},
                                unique = ["facility", "state"])
        facilities = geocode_facilities(facilities)
        facilities.to_csv("src/batch/facilities.txt", index=False)

    # Option 2: Using pre-geocoded facilities data (no API calls)
    elif enable_google_api_key.upper() == "FALSE":
        print("Warning: GOOGLE_API_KEY not set. Using pre-geocoded facilities data.")
        facilities = pd.read_csv("src/batch/facilities.txt")

    # 4. Transform datasets to match the database schema
    entities, nger, facilities = transform_nger(nger, facilities)
    renewable_projects = transform_renewables(renew_approved, renew_committed, renew_probable, facilities)
    abs_population = transform_abs(abs)

    # 5. Initialize the database with PostGIS extension and schema
    init_db()
    load_data(facilities, "facilities", geometry=True)
    load_data(entities, "entities")
    load_data(nger, "nger_emissions_generation")
    load_data(renewable_projects, "renewable_projects")
    load_data(abs_population, "abs_population")

    # 6. Data Exploration & Visualization

    # 6.1 Electricity Generation per Capita per State Trend
    electricity_generation_per_state_trend(range(2014, 2025))
    # 6.2 Emission CO2 per Capita per State Trend
    emission_generation_per_state_trend(range(2014, 2025))
    # 6.3 Geospatial distribution of fuel types
    geospatial_distribution_fuel_type()


if __name__ == "__main__":
    run_pipeline()
