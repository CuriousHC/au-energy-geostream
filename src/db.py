"""
db.py
======
Database Utilities for PostgreSQL with PostGIS Support

Description:
------------
This module provides utility functions to manage a PostgreSQL database with PostGIS enabled. 
It supports schema initialization, table management, data loading, and query execution.

Functions:
----------
- create_db_engine(): Create and return an SQLAlchemy engine using .env credentials.
- init_db(): Initialize the database schema and enable PostGIS.
- drop_table(table_name): Drop a table if it exists.
- check_table_exists(table_name): Check if a table exists in the database.
- load_data(dataframe, table_name, geometry=False): Load data into a table, with optional geometry support.
- execute_query(query): Execute raw SQL queries and return results.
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
        print("[Database] Initialized with schema for storing transformed data.")
    except Exception as e:
        print(f"[Database] Error initializing database: {e}")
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
    """Check if a table exists in the database."""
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

def load_data(dataframe, table_name,  geometry=False, cleaned=False):
    """
    Load data into Postgres.
    If geometry=True → convert lat/lon into Point geometry and use to_postgis.
    If geometry=False → insert plain DataFrame with to_sql.
    Parameters:
    ----------
    dataframe (pd.DataFrame): to be loaded into the database.
    table_name (str): Name of the target table in the database.
    geometry (bool, optional): Whether to convert lat/lon to geometry (default is False).
    """
    engine = create_db_engine()

    try:
        if geometry:
            # Convert lat/lon → geometry column
            gdf = geographical_points(dataframe)

            # Drop the original lat/lon, postcode columns to avoid redundancy
            gdf = gdf.drop(columns=["postcode", "lat", "lon", "confidence_score"])

            gdf.to_postgis(
                name=table_name,
                con=engine,
                if_exists="append",
                index=False
                )
            print(f"[Database] GeoData inserted into table '{table_name}' successfully.")
        elif cleaned:
            dataframe.to_sql(
                table_name,
                engine,
                if_exists="replace",
                index=False
            )
            print(f"[Database] Cleaned data inserted into table '{table_name}' successfully.")
        else:
            dataframe.to_sql(
                table_name,
                engine,
                if_exists="append",
                index=False
            )
            print(f"[Database] Data inserted into table '{table_name}' successfully.")
    except Exception as e:
        print(f"[Database] Error inserting data into table '{table_name}': {e}")
    finally:
        engine.dispose()

def execute_query(query):
    """Execute a raw SQL query using SQLAlchemy."""
    engine = create_db_engine()
    try:
        with engine.connect() as connection:
            result = connection.execute(text(query))
            print("[Database]Query executed successfully.")
            return result.fetchall()
    except Exception as e:
        print(f"[Database] Error executing query: {e}")
    finally:
        engine.dispose()