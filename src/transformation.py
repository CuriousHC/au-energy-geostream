"""
transformation.py
=================
Handles schema definition + data transformation into DB-ready format.

Functions here:
---------------
- transform_nger(df_nger, df_facilities): Transform NGER data into nger fact and facilities & entity dimension tables.
- build_projects(df, status, facilities): Prepare renewable energy datasets for schema alignment.
- transform_renewables(df_approved, df_committed, df_probable, df_facilities): Combine renewable datasets into a unified fact table.
- transform_abs(df_abs): Transform ABS population data into a schema-aligned fact table.
- generate_schema(): Generate SQL `CREATE TABLE` statements for database initialization.
"""

import pandas as pd

def transform_nger(df_nger, df_facilities):
    """
    Transform NGER emissions and generation data into schema-aligned fact and dimension tables.

    Parameters:
    -------
    - df_nger (pd.DataFrame): Raw NGER emissions data containing facility, state, reporting entity, and other fields.
    - df_facilities (pd.DataFrame): Facilities data containing facility_id, facility name, and state.

    Returns:
    --------
    - entities (pd.DataFrame): Dimension table containing unique entities (reporting entities).
    - nger (pd.DataFrame): Fact table containing emissions and generation data aligned with the schema.
    - facilities (pd.DataFrame): Updated facilities dimension table with an "operating" flag.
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
    # Set lat/lon to None where confidence_score <= 65
    mask = facilities["confidence_score"] <= 65
    facilities.loc[mask, "lat"] = None
    facilities.loc[mask, "lon"] = None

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
    Combine approved, committed, and probable renewable datasets into a unified fact table.

    Parameters:
    -------
    - df_approved (pd.DataFrame): Cleaned dataset of approved renewable projects.
    - df_committed (pd.DataFrame): Cleaned dataset of committed renewable projects.
    - df_probable (pd.DataFrame): Cleaned dataset of probable renewable projects.
    - df_facilities (pd.DataFrame): Facilities data containing facility_id, facility name, and state.

    Returns:
    --------
    - renew_projects (pd.DataFrame): Unified fact table for renewable projects.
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
    Transform ABS population data into a schema-aligned fact table.

    Parameters:
    -------
    - df_abs(pd.DataFrame): Raw ABS population data.

    Returns:
    --------
    - abs_population(pd.DataFrame): Fact table containing population data aligned with the schema.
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

    Parameters:
    -------
    - None

    Returns:
    --------
    - schema_sql (str): SQL string containing `CREATE TABLE` statements for fact and dimension tables.
    """
    schema_sql = """

    -- Drop tables if they exist (for re-initialization)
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