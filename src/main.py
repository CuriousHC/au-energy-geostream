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
from cleaning import clean_datasets, integrate
from transformation import transform_for_schema
from augment import geocode_facilities, union_tables
from db import init_db, load_data

def run_pipeline():
    fetch_all()
    abs, nger, renew_approved, renew_committed, renew_probable = clean_datasets()

    # augmented = geocode_facilities(transformed)

    # integrated = integrate(cleaned)
    # transformed = transform_for_schema(integrated)
    init_db()
    # Examples: Load the data into the database
    load_data(abs, "abs")
    load_data(nger, "nger")
    load_data(renew_approved, "renew_approved")
    load_data(renew_committed, "renew_committed")   
    load_data(renew_probable, "renew_probable")

    # OR
    # load_data(augmented)

if __name__ == "__main__":
    run_pipeline()
