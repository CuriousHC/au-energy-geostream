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

def create_db_engine():
    """
    Create an SQLAlchemy engine for PostgreSQL.
    """
    load_dotenv()

    db_name = os.getenv("DB_NAME")
    db_user = os.getenv("DB_USER")
    db_password = os.getenv("DB_PASSWORD")
    db_host = os.getenv("DB_HOST")
    db_port = os.getenv("DB_PORT")

    if not all([db_name, db_user, db_password]):
        raise ValueError("Database credentials are missing in .env")

    engine = create_engine(f"postgresql+psycopg2://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}",echo=False)
    return engine

def initialize_database_with_engine():
    """
    Create tables in the database using SQLAlchemy engine and raw SQL.
    """
    engine = create_db_engine()

    try:
        # Generate the schema
        schema_sql  = generate_schema()

        # Execute the schema SQL using the engine
        with engine.begin() as connection: # begin() auto-commits or rolls back
            connection.execute(text(schema_sql))  # Execute schema creation
            print("Database tables created successfully.")
    except Exception as e:
        print(f"Error initializing database: {e}")
    finally:
        # Dispose of the engine after all operations are complete
        engine.dispose()

def insert_data(dataframe, table_name):
    """
    Insert data into the database using Pandas and SQLAlchemy.
    """
    engine = create_db_engine()

    try:
        # Insert the DataFrame into the specified table
        dataframe.to_sql(table_name, engine, if_exists="append", index=False)
        print(f"Data inserted into table '{table_name}' successfully.")
    except Exception as e:
        print(f"Error inserting data into table '{table_name}': {e}")
    finally:
        engine.dispose()  # Close the engine

def execute_query(query):
    """
    Execute a raw SQL query using the engine.
    """
    engine = create_db_engine()

    try:
        with engine.connect() as connection:
            result = connection.execute(query)
            print("Query executed successfully.")
            return result.fetchall()
    except Exception as e:
        print(f"Error executing query: {e}")
    finally:
        engine.dispose()  # Close the engine

def drop_table(table_name):
    """
    Drop a table from the database using SQLAlchemy.
    """
    engine = create_db_engine()

    try:
        with engine.begin() as connection:
            connection.execute(text(f"DROP TABLE IF EXISTS {table_name} CASCADE;"))
            print(f"Table '{table_name}' deleted successfully.")
    except Exception as e:
        print(f"Error deleting table '{table_name}': {e}")
    finally:
        engine.dispose()  # Close the engine


if __name__ == "__main__":
    # create_db_engine()
    # initialize_database_with_engine()
    # insert_data(dataframe, table_name) 
    # initialize_database_with_psycopg2()
    drop_table("facilities")
    drop_table("emissions")
    drop_table("projects")