"""
db.py
======
Handles PostgreSQL connection, schema creation, and loading.

Original Assignment Statement:
--------------------------------
"Implement this schema and store your data in either DuckDB or a PostgreSQL database. 
Whichever system you choose to install, make sure you include the spatial extensions 
(PostGIS for PostgreSQL)."
[COMP5339_2025s2_Assignment1.pdf]

Functions here:
---------------
- init_db(): create DB + tables (run DDL from transformation.generate_schema)
- load_data(): insert or bulk load DataFrames into the DB
"""

"""
db.py
======
Handles PostgreSQL connection, schema creation, and loading.
"""

import psycopg2
from psycopg2.extras import execute_batch
from transformation import generate_schema
from dotenv import load_dotenv
import os

# Load environment variables from .env
load_dotenv()

def get_connection():
    """Create and return a PostgreSQL connection using .env settings."""
    conn = psycopg2.connect(
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT"),
    )
    return conn

def init_db():
    """Initialise database schema with PostGIS extension."""
    schema_sql = generate_schema()
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS postgis;")
            cur.execute(schema_sql)
        conn.commit()
    print("✅ Database initialised with schema.")

def load_data(tables: dict):
    """Insert transformed DataFrames into PostgreSQL."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            for table_name, df in tables.items():
                if df.empty:
                    continue
                cols = list(df.columns)
                placeholders = ", ".join(["%s"] * len(cols))
                insert_sql = f"INSERT INTO {table_name} ({', '.join(cols)}) VALUES ({placeholders})"
                execute_batch(cur, insert_sql, df.values.tolist())
        conn.commit()
    print("✅ Data loaded into DB.")
