"""
transformation.py
=================
Handles schema definition + transformation into DB-ready format.

Original Assignment Statement:
--------------------------------
"Transform the processed and augmented data into a structured format suitable for analysis and visualization.
Specifically, you should:
• design a suitable database schema for storage in database, and
• implement this schema and store your data in either DuckDB or PostgreSQL (with PostGIS)."
[COMP5339_2025s2_Assignment1.pdf]

Functions here:
---------------
- transform_for_schema(): take integrated data and reshape into fact/dimension tables
- generate_schema(): return SQL CREATE TABLE statements for DB
"""

import os
import psycopg2
from psycopg2 import sql
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

def transform_for_schema(data: dict):
    """
    Create fact/dimension tables in DataFrame form.
    Example:
    - Fact: Emissions/Generation
    - Dimensions: PowerStations, Regions, Time
    """
    # TODO: reshape/normalize data
    return {}

def generate_schema():
    """
    Return SQL schema string for DB initialisation.
    Include fact + dimension tables, with PK/FK and PostGIS geometry for facilities.
    """
    #TODO: this is just a placeholder example
    #TODO: PLEASE UPDATE

    schema_sql = """
    CREATE TABLE facilities (
        facility_id SERIAL PRIMARY KEY,
        name_clean TEXT,
        state TEXT,
        postcode INT,
        fuel_source TEXT,
        capacity_mw NUMERIC,
        production_mwh NUMERIC,
        reporting_entity TEXT,
        type TEXT,
        geom GEOMETRY
    );

    -- Emissions
    CREATE TABLE emissions (
        emission_id SERIAL PRIMARY KEY,
        facility_id INT REFERENCES facilities(facility_id),
        year_start INT,
        year_end INT,
        scope1_emissions NUMERIC,
        scope2_emissions NUMERIC,
        total_emissions NUMERIC,
        emission_intensity NUMERIC
    );

    -- Projects
    CREATE TABLE projects (
        project_id SERIAL PRIMARY KEY,
        facility_id INT REFERENCES facilities(facility_id),
        status TEXT,
        capacity_mw NUMERIC,
        committed_date DATE,
        approval_date DATE,
        accreditation_code TEXT,
        with_sgu BOOLEAN
    );
    """
    
    return schema_sql

if __name__ == "__main__":
    print(generate_schema())