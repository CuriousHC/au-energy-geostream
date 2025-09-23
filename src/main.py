"""
main.py
========
Orchestrator / entry point for COMP5339 Assignment 1.

Original Assignment Statement:
--------------------------------
"Your team needs to develop Python programs to complete the following tasks:
1. Data Acquisition
2. Data Integration and Cleaning
3. Data Augmentation
4. Data Transformation and Storage
5. Documentation and Reporting"
[COMP5339_2025s2_Assignment1.pdf]

Steps in this script:
----------------------
- Call acquisition.py → fetch datasets (CER, ABS, Renewable stations)
- Call cleaning.py → clean + integrate datasets
- Call transformation.py → prepare schema-ready data
- Call augment.py → add geolocation via API (e.g., Nominatim)
- Call db.py → create schema and load into PostgreSQL with PostGIS
"""

from acquisition import fetch_all
from cleaning import clean_datasets
from transformation import transform_nger, transform_renewables, transform_abs
from augment import geocode_facilities, geographical_points, union_tables
from db import init_db, load_data
import pandas as pd

def run_pipeline():
    # fetch_all()
    abs, nger, renew_approved, renew_committed, renew_probable = clean_datasets()
    # Load the cleaned data into the database
    # load_data(abs, "cleaned_abs")
    # load_data(nger, "cleaned_nger")
    # load_data(renew_approved, "cleaned_renew_approved")
    # load_data(renew_committed, "cleaned_renew_committed")   
    # load_data(renew_probable, "cleaned_renew_probable")

    # augmented = geocode_facilities(transformed)
    # temporary load of facility table
    facilities = pd.read_csv("src/union.csv")


    # Transform datasets to match the database schema
    entities, nger, facilities = transform_nger(nger, facilities)
    renewable_projects = transform_renewables(renew_approved, renew_committed, renew_probable, facilities)
    abs_population = transform_abs(abs)  # Currently not used in DB schema

    # Initialize the database and load data into database
    init_db()
    load_data(facilities, "facilities", geometry=True)
    load_data(entities, "entities")
    load_data(nger, "nger_emissions_generation")
    load_data(renewable_projects, "renewable_projects")
    load_data(abs_population, "abs_population")

if __name__ == "__main__":
    run_pipeline()
