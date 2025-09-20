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

import pandas as pd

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
    schema_sql = """
    CREATE TABLE PowerStations (...);
    CREATE TABLE Emissions (...);
    CREATE TABLE Regions (...);
    """
    return schema_sql
