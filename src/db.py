"""
db.py
======
Database Utilities for PostgreSQL with PostGIS Support

Description:
------------
This module provides utility functions for managing a PostgreSQL database with PostGIS enabled. 
It includes functionality for initializing the database schema, loading data, and executing queries.

Assignment Context:
-------------------
"Implement this schema and store your data in either DuckDB or a PostgreSQL database. 
Whichever system you choose to install, make sure you include the spatial extensions 
(PostGIS for PostgreSQL)."
[COMP5339_2025s2_Assignment1.pdf]

Functions:
----------
- init_db(): Initialize the database schema (DDL execution).
- load_data(): Insert or bulk load DataFrames into the database.
- drop_table(): Drop a specific table from the database.
- execute_query(): Execute raw SQL queries.
"""
from sqlalchemy import create_engine, text
from transformation import generate_schema
from augment import geographical_points
from dotenv import load_dotenv
import os
import pandas as pd
import geopandas as gpd


def create_db_engine():
    """Create and return an SQLAlchemy engine."""
    load_dotenv()
    
    db_name = os.getenv("DB_NAME")
    db_user = os.getenv("DB_USER")
    db_password = os.getenv("DB_PASSWORD")
    db_host = os.getenv("DB_HOST")
    db_port = os.getenv("DB_PORT")

    if not all([db_name, db_user, db_password]):
        raise ValueError("Database credentials are missing in .env")

    engine = create_engine(f"postgresql+psycopg2://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}", echo=False)
    return engine

def init_db():
    """Initialize the database schema using SQLAlchemy."""
    engine = create_db_engine()
    schema_sql = generate_schema()

    try:
        with engine.begin() as connection:  # Automatically starts a transaction
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))  # Enable PostGIS
            connection.execute(text(schema_sql))  # Execute schema creation
        print("Database initialized with schema.")
    except Exception as e:
        print(f"Error initializing database: {e}")
    finally:
        engine.dispose()

def drop_table(table_name):
    """Drop a table from the database using SQLAlchemy."""
    engine = create_db_engine()

    try:
        with engine.begin() as connection:
            connection.execute(text(f"DROP TABLE IF EXISTS {table_name} CASCADE;"))
        print(f"Table '{table_name}' deleted successfully.")
    except Exception as e:
        print(f"Error deleting table '{table_name}': {e}")
    finally:
        engine.dispose()

def check_table_exists(table_name):
    engine = create_db_engine()
    try:
        with engine.connect() as connection:
            result = connection.execute(text(f"SELECT to_regclass('public.{table_name}');"))
            if result.scalar() is None:
                print(f"Table '{table_name}' does not exist.")
            else:
                print(f"Table '{table_name}' exists.")
    finally:
        engine.dispose()

def load_data(dataframe, table_name,  geometry=False):
    """Load data into Postgres.
    If geometry=True → convert lat/lon into Point geometry and use to_postgis.
    If geometry=False → insert plain DataFrame with to_sql."""
    engine = create_db_engine()

    try:
        if geometry:
            # Convert lat/lon → geometry column
            gdf = geographical_points(dataframe)

            # Drop the original lat/lon, postcode columns to avoid redundancy
            gdf = gdf.drop(columns=["postcode", "lat", "lon"])

            gdf.to_postgis(
                name=table_name,
                con=engine,
                if_exists="append",
                index=False
                )
            print(f"GeoData inserted into table '{table_name}' successfully.")
        else:
            dataframe.to_sql(
                table_name,
                engine,
                if_exists="append",
                index=False
            )
            print(f"Data inserted into table '{table_name}' successfully.")
    except Exception as e:
        print(f"Error inserting data into table '{table_name}': {e}")
    finally:
        engine.dispose()

def execute_query(query):
    """Execute a raw SQL query using SQLAlchemy."""
    engine = create_db_engine()
    try:
        with engine.connect() as connection:
            result = connection.execute(text(query))
            print("Query executed successfully.")
            return result.fetchall()
    except Exception as e:
        print(f"Error executing query: {e}")
    finally:
        engine.dispose()


if __name__ == "__main__":
    
    # Initialize the database
    # init_db()
    # Drop tables if needed
    drop_table("abs_population")
    drop_table("nger_emissions_generation")
    drop_table("renewable_projects")
    drop_table("facilities")
    drop_table("entities")
    drop_table("abs")
    drop_table("nger")
    drop_table("renew_approved")
    drop_table("renew_committed")
    drop_table("renew_probable")

    # # Example DataFrame to load
    # data = {
    #     "name_clean": ["Facility A", "Facility B"],
    #     "state": ["NSW", "VIC"],
    #     "postcode": [2000, 3000],
    #     "fuel_source": ["Solar", "Wind"],
    #     "capacity_mw": [50.0, 100.0],
    #     "production_mwh": [100000.0, 200000.0],
    #     "reporting_entity": ["Entity A", "Entity B"],
    #     "type": ["Renewable", "Renewable"],
    #     "geom": ["POINT(151.2093 -33.8688)", "POINT(144.9631 -37.8136)"]
    # }
    # df = pd.DataFrame(data)
    # # Load the data into the database
    # load_data(df, "facilities")
    # # Check if the table exists
    # check_table_exists("facilities")
    # # Execute the query and print the results
    # results = execute_query("SELECT * FROM facilities LIMIT 5;")
    # if results:
    #     print("Query Results:")
    #     for row in results:
    #         print(row)