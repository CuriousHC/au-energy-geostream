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

from ast import If
import os
import psycopg2
from psycopg2 import sql
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

def transform_nger(df_nger, df_facilities):
    """
    Transform NGER emissions/generation into schema-aligned fact table.
    - facilities: DataFrame with facility_id, facility, state
    - df_nger: raw NGER emissions data (facility, state, reporting_entity, etc.)
    """

    df_nger = df_nger.rename(columns={
        "facility_name": "facility",
        "reporting_entity": "entity_name",
        "reporting_year_end": "year"
    })
    # -------- Entities (dimension) --------
    entities = df_nger[["entity_name"]].drop_duplicates().reset_index(drop=True)
    entities.insert(0, "entity_id", range(1, len(entities) + 1))

    # -------- NGER fact table --------
    nger = (
        df_nger.merge(
            df_facilities[["facility_id", "facility", "state"]],
            on=["facility", "state"],
            how="left"
        )
        .merge(entities, on="entity_name", how="left")
    )
    # -------- Unmatched facilities check --------
    unmatched = df_nger[df_nger["facility"].isin(
        nger[nger["facility_id"].isna()]["facility"]
    )]
    if not unmatched.empty:
        print(f"Warning: {len(unmatched)} unmatched facilities in NGER data.")
        unmatched = unmatched.merge(
            df_facilities[["facility_id", "facility", "state"]],
            on=["facility", "state"],
            how="left"
        )

    # Align with schema
    nger = nger.rename(columns={
        "electricity_production_mwh": "generation_mwh",
        "total_scope_1_emissions_t_co2e": "emissions_scope1_t_co2e",
        "total_scope_2_emissions_t_co2e": "emissions_scope2_t_co2e",
        "total_emissions_t_co2e": "emissions_total_t_co2e",
        "emission_intensity_t_co2e_mwh": "emission_intensity",
    })[[
        "facility_id", "entity_id", "year", "generation_mwh",
        "emissions_scope1_t_co2e", "emissions_scope2_t_co2e",
        "emissions_total_t_co2e", "emission_intensity", "grid"
    ]]

    # Add NGER Primary Key
    nger = nger.reset_index(drop=True)
    nger.insert(0, "record_id", range(1, len(nger) + 1))

    # -------- Update facilities with operating flag --------
    facilities = df_facilities.copy()
    operating_ids = nger["facility_id"].dropna().unique()
    facilities["operating"] = facilities["facility_id"].isin(operating_ids) # If facility_id is in NGER → True. If not → False.

    return entities, nger, facilities

def build_projects(df, status, facilities):
    """
    Prepare a renewables dataset and align to schema.
    - source: "approved" | "committed" | "probable"
    """

    # Different column mappings
    if status == "approved":
        df = df.rename(columns={
            "power_station_name": "facility",
            "installed_capacity_mw": "capacity_mw",
        })
    elif status == "committed":  # committed
        df = df.rename(columns={
            "project_name": "facility",
            "mw_capacity": "capacity_mw",
            "committed_date_mm_yy": "committed_date"
            })
    elif status == "probable":  # probable
        df = df.rename(columns={
            "project_name": "facility",
            "mw_capacity": "capacity_mw",
            })

    df["status"] = status

    # Merge with facilities
    df = df.merge(
        facilities[["facility_id", "facility", "state"]],
        on=["facility", "state"],
        how="left"
    )

    # ---- Add last_updated timestamp ----
    df["last_updated"] = pd.Timestamp.now()

    # ---- Select schema-specific columns ----
    if status == "approved":
        keep_cols = [
            "facility_id", "status", "capacity_mw",
            "approval_date", "accreditation_start_date", "accreditation_code",
            "with_sgu", "last_updated"
        ]

    elif status == "committed":
        keep_cols = [
            "facility_id", "status", "capacity_mw", "committed_date", "last_updated"
        ]
    elif status == "probable":
        keep_cols = [
            "facility_id", "status", "capacity_mw", "last_updated"
        ]

    return df[keep_cols]

def transform_renewables(df_approved, df_committed, df_probable, df_facilities):
    """
    Transform CER renewables datasets into schema-aligned fact table.
    Joins with facilities to get facility_id and with_sgu flag.
    Returns renewables_projects fact table and unmatched facilities.
    """
    # Build and combine all three datasets
    approved  = build_projects(df_approved, "approved", df_facilities)
    committed = build_projects(df_committed, "committed", df_facilities)
    probable  = build_projects(df_probable, "probable", df_facilities)

    # Combine
    renew_projects = pd.concat([approved, committed, probable], ignore_index=True)
    renew_projects.insert(0, "project_id", range(1, len(renew_projects) + 1))


    # Unmatched check
    unmatched = renew_projects[renew_projects["facility_id"].isna()]
    if not unmatched.empty:
        print(f"Warning: {len(unmatched)} unmatched facilities in renewables data.")
        unmatched = unmatched.merge(
            df_facilities[["facility_id", "facility", "state"]],
            on=["facility", "state"],
            how="left"
        )

    return renew_projects

def transform_abs(df_abs):
    """
    Transform ABS population data into schema-aligned fact table.
    Matches column names with dashes (as in CSV).
    """
    df_abs = df_abs.rename(columns={
        "working_age_population_aged_15-64_years_count": "working_age_population_aged_15_64_years_count",
        "working_age_population_aged_15-64_years_percent": "working_age_population_aged_15_64_years_percent",
        "children_population_aged_0-14_years_count": "children_population_aged_0_14_years_count",
        "children_population_aged_0-14_years_percent": "children_population_aged_0_14_years_percent"})

    keep_cols = [
        "state", "year",
        "estimated_resident_population_count",
        "population_density_persons_per_km2",
        "estimated_resident_population_males_count",
        "estimated_resident_population_females_count",
        "median_age_males_years",
        "median_age_females_years",
        "median_age_persons_years",
        "working_age_population_aged_15_64_years_count",
        "working_age_population_aged_15_64_years_percent",
        "children_population_aged_0_14_years_count",
        "children_population_aged_0_14_years_percent",
        "elderly_population_aged_65_years_and_over_count",
        "elderly_population_aged_65_years_and_over_percent",
        "births_count",
        "total_fertility_rate_births_per_female_rate",
        "deaths_count",
        "standardised_death_rate_per_1000_people_rate"
    ]

    abs_population = df_abs[keep_cols].copy()

    # Add PK
    abs_population = abs_population.reset_index(drop=True)
    abs_population.insert(0, "pop_id", range(1, len(abs_population) + 1))

    return abs_population

def generate_schema():
    """
    Return SQL schema string for DB initialisation.
    Include fact + dimension tables, with PK/FK and PostGIS geometry for facilities.
    """
    schema_sql = """

    -- Drop tables if they exist (for re-initialization)
    DROP TABLE IF EXISTS cleaned_abs CASCADE;
    DROP TABLE IF EXISTS cleaned_nger CASCADE;
    DROP TABLE IF EXISTS cleaned_renew_approved CASCADE;
    DROP TABLE IF EXISTS cleaned_renew_committed CASCADE;
    DROP TABLE IF EXISTS cleaned_renew_probable CASCADE;

    DROP TABLE IF EXISTS abs_population CASCADE;
    DROP TABLE IF EXISTS renewable_projects CASCADE;
    DROP TABLE IF EXISTS nger_emissions_generation CASCADE;
    DROP TABLE IF EXISTS entities CASCADE;
    DROP TABLE IF EXISTS facilities CASCADE;        

    -- Facilities
    CREATE TABLE facilities (
        facility_id SERIAL PRIMARY KEY,
        facility TEXT NOT NULL,
        state VARCHAR(5), -- e.g., NSW, VIC and Other
        fuel_source TEXT,
        operating BOOLEAN DEFAULT FALSE, -- if in NGER
        geometry GEOMETRY(Point, 4326) -- store as lat/lon in WGS84
    );

    -- Entities
    CREATE TABLE entities (
        entity_id SERIAL PRIMARY KEY,
        entity_name TEXT NOT NULL     -- as reported in NGER
    );

    -- NGER
    CREATE TABLE nger_emissions_generation (
        record_id SERIAL PRIMARY KEY,
        facility_id INT NOT NULL REFERENCES facilities(facility_id),
        entity_id INT NOT NULL REFERENCES entities(entity_id),
        year INT NOT NULL,  -- reporting year = END of financial year (e.g. 2019 = FY2018/19)

        generation_mwh NUMERIC,          -- electricity produced
        emissions_scope1_t_co2e NUMERIC, -- direct emissions
        emissions_scope2_t_co2e NUMERIC, -- indirect electricity emissions
        emissions_total_t_co2e NUMERIC,  -- scope1 + scope2 (from CER)
        emission_intensity NUMERIC,      -- scope1 / generation_mwh

        grid TEXT                        -- NEM, SWIS, NWIS, Off-grid, Mt Isa
    );

    -- Renewable Projects
    CREATE TABLE renewable_projects (
        project_id SERIAL PRIMARY KEY,
        facility_id INT NOT NULL REFERENCES facilities(facility_id),
        status TEXT CHECK (status IN ('approved', 'committed', 'probable')) NOT NULL,
        capacity_mw NUMERIC,
        accreditation_start_date DATE,
        committed_date DATE,                
        approval_date DATE,                 
        accreditation_code TEXT,     -- CER accreditation code
        with_sgu BOOLEAN DEFAULT FALSE,     -- with upgraded small generation unit
        last_updated TIMESTAMP DEFAULT now() -- track last update time
    );

    -- ABS Population Data
    CREATE TABLE abs_population (
        pop_id SERIAL PRIMARY KEY,
        state VARCHAR(5) NOT NULL,  -- NSW, VIC, other
        year INT NOT NULL,       -- calendar year

        estimated_resident_population_count NUMERIC,
        population_density_persons_per_km2 NUMERIC,
        estimated_resident_population_males_count NUMERIC,
        estimated_resident_population_females_count NUMERIC,
        median_age_males_years NUMERIC,
        median_age_females_years NUMERIC,
        median_age_persons_years NUMERIC,
        working_age_population_aged_15_64_years_count NUMERIC,
        working_age_population_aged_15_64_years_percent NUMERIC,
        children_population_aged_0_14_years_count NUMERIC,
        children_population_aged_0_14_years_percent NUMERIC,
        elderly_population_aged_65_years_and_over_count NUMERIC,
        elderly_population_aged_65_years_and_over_percent NUMERIC,
        births_count NUMERIC,
        total_fertility_rate_births_per_female_rate NUMERIC,
        deaths_count NUMERIC,
        standardised_death_rate_per_1000_people_rate NUMERIC
    );
    """
    return schema_sql

if __name__ == "__main__":
    
    df_nger = pd.read_csv("data/cleaned/nger/nger_emissions_generation_cleaned.csv")
    df_facilities = pd.read_csv("src/union.csv")
    entities, nger, facilities = transform_nger(df_nger, df_facilities)

    # Print outputs
    print("\n--- Entities (dimension) ---")
    print(entities.head())

    print("\n--- NGER fact table ---")
    print(nger.head())

    print("\n--- Unmatched facilities ---")
    print(facilities[["facility", "state"]].drop_duplicates())

    df_renewables_approved = pd.read_csv("data/cleaned/renewables/renewables_approved_cleaned.csv")
    df_renewables_committed = pd.read_csv("data/cleaned/renewables/renewables_committed_cleaned.csv")
    df_renewables_probable = pd.read_csv("data/cleaned/renewables/renewables_probable_cleaned.csv")

    projects_fact = transform_renewables(
        df_renewables_approved, df_renewables_committed, df_renewables_probable, df_facilities
    )

    print("\n--- Renewables Projects Fact Table ---")
    print(projects_fact.head())


    df_abs = pd.read_csv("data/cleaned/abs/abs_population_cleaned.csv")
    abs_fact = transform_abs(df_abs)

    print("--- ABS Population fact table ---")
    print(abs_fact.head())