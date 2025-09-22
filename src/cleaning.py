"""
cleaning.py
=============
Handles **Data Cleaning + Integration**.

Original Assignment Statement:
--------------------------------
"Combine the retrieved data into a single, consolidated database. 
Tasks may include handling missing values, converting data types, and filtering out 
irrelevant or inconsistent data."
[COMP5339_2025s2_Assignment1.pdf]

Functions:
----------
- clean_datasets(): apply dataset-specific fixes (types, missing values, renaming)
- integrate(): merge NGER + Renewable + ABS data into a unified structure
"""
import os
import re
import json
import pandas as pd
import numpy as np
from rapidfuzz import process

def to_pd(data, file_type='csv', sheets=None):
    """
    Convert raw data (file path or URL) to a pandas DataFrame.
    Supports 'csv' and 'excel' file types.
    """
    if file_type == 'csv':
        return pd.read_csv(data)
    elif file_type == 'excel':
        all_sheets = pd.read_excel(data, sheet_name=sheets, header=6)
        return all_sheets
    else:
        raise ValueError("Unsupported file type. Use 'csv' or 'excel'.")
    
def normalize_entity(name: str) -> str:
    if pd.isna(name):
        return name
    name = name.strip()
    # remove dots
    name = name.replace(".", "")
    # collapse multiple spaces
    name = " ".join(name.split())
    # fix single-letter spacing (e.g. "C S ENERGY" -> "CS ENERGY")
    name = re.sub(r"\b([A-Z])\s+([A-Z])\b", r"\1\2", name, flags=re.IGNORECASE)
    # standardize suffixes
    name = name.replace(" LIMITED", " LTD")
    name = name.replace(" PROPRIETARY LIMITED", " PTY LTD")
    name = name.replace(" PTY LIMITED", " PTY LTD")
    # collapse spaces again (after substitutions)
    name = " ".join(name.split())
    return name.upper()

def normalize_facility(name: str) -> str:
    if pd.isna(name):
        return name
    name = name.strip()
    # Remove Pty Ltd, Proprietary Limited, Limited
    name = re.sub(r"\bPTY\.?\s*LTD\.?\b", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\bPROPRIETARY LIMITED\b", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\bLIMITED\b", "", name, flags=re.IGNORECASE)
    # Remove punctuation (except - & ())
    name = re.sub(r"[^\w\s&\-\(\)]", "", name)
    # Collapse multiple spaces
    name = re.sub(r"\s+", " ", name)
    # Title case
    name = name.title()
    return name.strip()

# ========== NGER Specific Cleaning ==========
def combine_nger_csvs():
    """
    Combine all NGER CSV files in a folder into a single DataFrame.
    Adds a 'year' column extracted from the file names.

    Parameters:
    -----------
    folder_path : str
        Path to the folder containing NGER CSV files.

    Returns:
    --------
    pd.DataFrame
        Combined DataFrame with a 'year' column.
    """

    with open("data/raw/nger/nger_api_id.json") as f:
        id_map = json.load(f)
    id_to_year = {item["id"]: (item["start_year"], item["end_year"]) for item in id_map}

    files = [
    "data/raw/nger/nger_emissions_generation_2015_ID0075.csv",
    "data/raw/nger/nger_emissions_generation_2016_ID0076.csv",
    "data/raw/nger/nger_emissions_generation_2017_ID0077.csv",
    "data/raw/nger/nger_emissions_generation_2018_ID0078.csv",
    "data/raw/nger/nger_emissions_generation_2019_ID0079.csv",
    "data/raw/nger/nger_emissions_generation_2020_ID0080.csv",
    "data/raw/nger/nger_emissions_generation_2021_ID0081.csv",
    "data/raw/nger/nger_emissions_generation_2022_ID0082.csv",
    "data/raw/nger/nger_emissions_generation_2023_ID0083.csv",
    "data/raw/nger/nger_emissions_generation_2024_ID0243.csv"
    ]

    col_mapping = {
        # Reporting entity
        "Controlling corporation": "Reporting entity",
        "Reporting Entity": "Reporting entity",
        "reporting entity": "Reporting entity",
        
        # Facility name
        "Facility name": "Facility Name",
        "facility name": "Facility Name",

        # Type
        "type": "Type",

        # State
        "state": "State",
        
        # Energy production
        "Electricity production GJ": "Electricity Production GJ",
        "Electricity Production GJ": "Electricity Production GJ",
        "Electricity Production Mwh": "Electricity Production MWh",
        "Electricity production MWh": "Electricity Production MWh",
        "electricity production MWh": "Electricity Production MWh",
        
        # Emissions
        "Total Scope 1 Emissions t CO2 e": "Total scope 1 emissions t CO2e",
        "Scope 1 t CO2 e": "Total scope 1 emissions t CO2e",
        "Total scope 1 emissions t CO2 e": "Total scope 1 emissions t CO2e",
        "Total Scope 2 Emissions t CO2 e": "Total scope 2 emissions t CO2e",
        "Total Scope 2 Emissions t CO2 e 2": "Total scope 2 emissions t CO2e",
        "Total scope 2 emissions t CO2 e": "Total scope 2 emissions t CO2e",
        "Total emissions t CO2 e": "Total emissions t CO2e",
        "Scope 2 t CO2 e": "Total scope 2 emissions t CO2e",
        "Total Emissions t CO2 e": "Total emissions t CO2e",
        "total emissions t CO2 e": "Total emissions t CO2e",
        
        # Emission intensity
        "Emission Intensity t Mwh": "Emission intensity t CO2e MWh",
        "Emission intensity t CO2 e MWh": "Emission intensity t CO2e MWh",
        "Emission Intensity t CO2 e MWh": "Emission intensity t CO2e MWh",
        "Emission intensity": "Emission intensity t CO2e MWh",
        # Grid Connected
        "Grid connected": "Grid Connected",
        "Grid Connected2": "Grid Connected",
        
        # Grid
        "grid": "Grid",
        
        # Primary Fuel
        "Primary fuel": "Primary Fuel",
        "primary fuel": "Primary Fuel",
        
        # Important Notes
        "Important notes": "Important Notes",
        "important notes": "Important Notes"
    }
    
    final_columns = [
        "Reporting entity",
        "Facility Name",
        "Type",
        "State",
        "Electricity Production GJ",
        "Electricity Production MWh",
        "Total scope 1 emissions t CO2e",
        "Total scope 2 emissions t CO2e",
        "Total emissions t CO2e",
        "Emission intensity t CO2e MWh",
        "Grid Connected",
        "Grid",
        "Primary Fuel",
        "Important Notes"
    ]
    combined_df = pd.DataFrame()

    for f in files:
        fname = os.path.basename(f)
        file_id = fname.split("_")[-1].replace(".csv", "")
        df = to_pd(f, file_type="csv")
        if not isinstance(df, pd.DataFrame):
            raise ValueError(f"{f} did not return a DataFrame, got {type(df)}")

        # Rename inconsistent columns
        df = df.rename(columns=col_mapping)
        for col in final_columns:
            if col not in df.columns:
                df[col] = None
                print(f"Warning: Column '{col}' not found in {f}, filling with None.")
        df = df[final_columns]
        
        # Add reporting year from JSON mapping
        if file_id in id_to_year:
            df["Reporting_Year_Start"] = id_to_year[file_id][0]
            df["Reporting_Year_End"] = id_to_year[file_id][1]
        else:
            df["Reporting_Year_Start"] = None
            df["Reporting_Year_End"] = None
            print(f"Warning: File ID {file_id} not found in id_to_year mapping.")

        # Drop columns that are entirely NaN before concatenation
        df = df.dropna(how='all', axis=1)

        # Append to the combined DataFrame
        combined_df = pd.concat([combined_df, df], ignore_index=True)

        combined_df.to_csv("data/cleaned/nger/nger_emissions_generation_all.csv", index=False)
        print(f"Combined {id_to_year[file_id][1]} NGER data saved to 'data/cleaned/nger/nger_emissions_generation_all.csv'")


    return combined_df

def clean_nger():
    """
    Clean and standardize the combined NGER dataset:
    - unify dtypes
    - normalize categorical values
    - handle missing values
    - add validation checks (GJ vs MWh, Scope totals)
    """
    # Combine NGER data
    df = combine_nger_csvs()

    # Drop redundant rows 
    # Drop Type is - or C (corporate totals)
    df = df[df["Type"].isin(["F", "FA"])]

    # Drop grand total rows
    df = df[~df["Reporting entity"].isin(["Grand Total", "Grid connected Total"])]

    # Duplicate CHECK
    # dupes = df[df.duplicated(subset=["reporting_year_end", "facility_name_clean"], keep=False)]

    # Drop rows for duplicate facilities (Joint ventures reported twice based on important notes and duplicate checks)
    df = df[~(
        (
            (df["Reporting entity"].str.lower().isin([
                "ozgen holdings australia pty ltd",
                "genuity pty ltd"
            ])) &
            (df["Facility Name"].str.contains("Callide C Power Station", case=False))
        ) |
        (
            (df["Reporting entity"].str.lower().isin([
                "apt pipelines limited",
                "apa infrastructure limited"
            ])) &
            (df["Facility Name"].str.contains("Daandine Power Station", case=False))
        ) | (
            (df["Reporting entity"].str.lower().isin([
                "oakey 1 asset company pty ltd"
            ])) &
            (df["Facility Name"].str.contains("Oakey 1 Solar Farm", case=False)) # Oakey 1 Solar Farm reported by two entities same amount
        )
    )]

    # Drop rows with emission not available
    df = df[~(df["Important Notes"].str.contains("electricity production data is unavailable", case=False, na=False))]

    # Drop columns important notes
    df = df.drop(columns=["Important Notes"])

    # Standardize Reporting Entity names
    df["Reporting entity"] = df["Reporting entity"].apply(normalize_entity)

    # Standardize Facility names
    # Step 1: Normalize
    df["Facility Name Clean"] = df["Facility Name"].apply(normalize_facility)

    # Step 2: Canonical list
    canonical = list(df["Facility Name Clean"].unique())

    # Step 3: Fuzzy mapping
    mapping = {}
    for name in df["Facility Name Clean"].unique():
        match, score, _ = process.extractOne(name, canonical, score_cutoff=90)
        mapping[name] = match if match else name
        if score < 90:
            print(f"Warning: Low match score for '{name}': {score}")

    df["Facility Name Clean"] = df["Facility Name Clean"].replace(mapping)

    # Reorder so it's the first column
    cols = ["Facility Name Clean"] + [c for c in df.columns if c != "Facility Name Clean"]
    df = df[cols]

    # Unify dtypes
    numeric_cols = [
        "Electricity Production GJ",
        "Electricity Production MWh",
        "Total scope 1 emissions t CO2e",
        "Total scope 2 emissions t CO2e",
        "Total emissions t CO2e",
        "Emission intensity t CO2e MWh",
    ]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")

    # Case 1: Fill Scope 1 = 0 if missing AND Total matches Scope 2
    mask = (
        df["Total scope 1 emissions t CO2e"].isna() &
        (df["Total emissions t CO2e"].fillna(0) == df["Total scope 2 emissions t CO2e"].fillna(0))
    )
    df.loc[mask, "Total scope 1 emissions t CO2e"] = 0

    # Fill Emission intensity NaN -> 0
    df["Emission intensity t CO2e MWh"] = df["Emission intensity t CO2e MWh"].fillna(0)

    # Handle text-based/categorical values
    replace_missing = ["Type", "State", "Grid Connected", "Grid", "Primary Fuel", "Important Notes"]
    for col in replace_missing:
        if col in df.columns:
            df[col] = df[col].replace("-", np.nan)

    # Case 2: Scope 2 missing but Total == Scope 1 → Scope 2 = 0
    mask2 = (
        df["Total scope 2 emissions t CO2e"].isna() &
        (df["Total emissions t CO2e"].fillna(0) == df["Total scope 1 emissions t CO2e"].fillna(0))
    )
    df.loc[mask2, "Total scope 2 emissions t CO2e"] = 0

    # Case 3: Emission intensity NaN → 0
    df["Emission intensity t CO2e MWh"] = df["Emission intensity t CO2e MWh"].fillna(0)

    # Normalize categorical values
    categorical_cols = ["Type", "State", "Grid Connected", "Grid", "Primary Fuel"]
    for col in categorical_cols:
        if col in df.columns:
            df[col] = df[col].astype("category")

    # Rename Columns to snake_case
    df.columns = [col.lower().replace(" - ", "_").replace(" ", "_")for col in df.columns]

    df.to_csv("data/cleaned/nger/nger_emissions_generation_cleaned.csv", index=False)
    print("Cleaned NGER data saved to 'data/cleaned/nger/nger_emissions_generation_cleaned.csv'")

    return df

# ========== ABS Specific Cleaning ==========

def clean_abs_population(abs_sheet):
    """
    Apply cleaning to ABS dataset Table 1.

    Includes:
    - Filter to only States and Territories
    - Rename columns for clarity
    - Standardize state names to abbreviations
    - Convert data types appropriately
    - Handle missing values
    - Remove irrelevant columns
    - Aggregate age groups
    - Save cleaned data to CSV
    - Return cleaned DataFrame
    """
    abs_cleaned = abs_sheet.copy()

    # Only retain relevant rows - States and Territories
    code_to_keep = ["1", "2", "3", "4", "5", "6", "7", "8", "9"]
    abs_cleaned = abs_cleaned[abs_cleaned['Code'].isin(code_to_keep)]

    # Change "Label" column to "State"
    abs_cleaned.rename(columns={"Label": "State"}, inplace=True)

    # Change naming convention to abbreviation
    abbr = {
        "New South Wales": "NSW",
        "Victoria": "VIC",
        "Queensland": "QLD",
        "South Australia": "SA",
        "Western Australia": "WA",
        "Tasmania": "TAS",
        "Northern Territory": "NT",
        "Australian Capital Territory": "ACT",
        "Other Territories": "Other"
    }
    abs_cleaned['State'] = abs_cleaned['State'].replace(abbr)

    # Only keep relevant columns
    cols_to_keep = [
        "State",
        "Year",
        "Estimated resident population (no.)",
        "Population density (persons/km2)",
        "Estimated resident population - males (no.)",
        "Estimated resident population - females (no.)",
        "Median age - males (years)",
        "Median age - females (years)",
        "Median age - persons (years)",
        "Working age population (aged 15-64 years) (no.)",
        "Working age population (aged 15-64 years) (%)",
        "Births (no.)",
        "Total fertility rate (births per female) (rate)",
        "Deaths (no.)",
        "Standardised death rate (per 1,000 people) (rate)",
        "Persons - 0-4 years (no.)",
        "Persons - 5-9 years (no.)",
        "Persons - 10-14 years (no.)",
        "Persons - 65-69 years (no.)",
        "Persons - 70-74 years (no.)",
        "Persons - 75-79 years (no.)",
        "Persons - 80-84 years (no.)",
        "Persons - 85 and over (no.)"
    ]

    abs_cleaned = abs_cleaned[cols_to_keep]

    # Changed the default value "-" to pd.NA
    abs_cleaned.replace("-", pd.NA, inplace=True)

    # Standardize types 
    for col in abs_cleaned.columns:
        if col == "State":
            continue
        elif col == "Year" or "(no.)" in col:
            abs_cleaned[col] = pd.to_numeric(abs_cleaned[col], errors='coerce').astype('Int64')
        else:
            abs_cleaned[col] = pd.to_numeric(abs_cleaned[col], errors='coerce').astype(float)
    
    # Transformations
    ## Add "children_population_aged_0-14_years_count" column
    children_count = (
        abs_cleaned["Persons - 0-4 years (no.)"] +
        abs_cleaned["Persons - 5-9 years (no.)"] +
        abs_cleaned["Persons - 10-14 years (no.)"]
    )
    abs_cleaned.insert(11, "children_population_aged_0-14_years_count", children_count)

    children_percent = (
        abs_cleaned["children_population_aged_0-14_years_count"] / abs_cleaned["Estimated resident population (no.)"] * 100
    ).round(1)
    abs_cleaned.insert(12, "children_population_aged_0-14_years_percent", children_percent)

    ## Add "elderly_population_aged_65_years_and_over_count" column
    elderly_count = (
        abs_cleaned["Persons - 65-69 years (no.)"] +
        abs_cleaned["Persons - 70-74 years (no.)"] +
        abs_cleaned["Persons - 75-79 years (no.)"] +
        abs_cleaned["Persons - 80-84 years (no.)"] +
        abs_cleaned["Persons - 85 and over (no.)"]
    )
    abs_cleaned.insert(13, "elderly_population_aged_65_years_and_over_count", elderly_count)

    elderly_percent = (
        abs_cleaned["elderly_population_aged_65_years_and_over_count"] / abs_cleaned["Estimated resident population (no.)"] * 100
    ).round(1)
    abs_cleaned.insert(14, "elderly_population_aged_65_years_and_over_percent", elderly_percent)

    # Drop the individual age group columns
    abs_cleaned.drop(columns=[
        "Persons - 0-4 years (no.)",
        "Persons - 5-9 years (no.)",
        "Persons - 10-14 years (no.)",
        "Persons - 65-69 years (no.)",
        "Persons - 70-74 years (no.)",
        "Persons - 75-79 years (no.)",
        "Persons - 80-84 years (no.)",
        "Persons - 85 and over (no.)"
    ], inplace=True)

    # Drop rows if all columns are NaN except "State" and "Year"
    abs_cleaned = abs_cleaned.dropna(thresh=3)
    
    # Standardize column names
    abs_cleaned.columns = [col.lower().replace(" - ", "_").replace(" ", "_").replace("(", "").\
                        replace(")", "").replace(".", "").replace(",", "").replace("/", "_per_").\
                        replace("%", "percent").replace("_no", "_count") for col in abs_cleaned.columns]

    # Save cleaned ABS data to CSV
    abs_cleaned.to_csv('data/cleaned/abs/abs_population_cleaned.csv', index=False)
    print("Cleaned ABS Population data saved to 'data/cleaned/abs/abs_population_cleaned.csv'")

    return abs_cleaned

# ========== Renewables Specific Cleaning ==========

def clean_renew_approved():

    df = pd.read_csv('data/raw/renewables/approved_power_stations.csv')

    # Strip whitespace in text columns
    for col in ["Accreditation code", "Power station name", "State", "Fuel Source (s)"]:
        df[col] = df[col].astype(str).str.strip()

    # Parse dates
    df["Accreditation start date"] = pd.to_datetime(df["Accreditation start date"], errors="coerce", format="%d/%m/%Y")
    df["Approval date"] = pd.to_datetime(df["Approval date"], errors="coerce", format="%d/%m/%Y")
    
    # Clean station names
    # Remove trailing/leading whitespace
    df["Power station name clean"] = df["Power station name"].str.strip()

    # Reorder so it's the first column
    cols = ["Power station name clean"] + [c for c in df.columns if c != "Power station name clean"]
    df = df[cols]

    # # Normalize case (Title Case)
    # df["Power station name"] = df["Power station name"].str.title()
    # Replace bad dash encoding with a normal hyphen
    df["Power station name clean"] = (
        df["Power station name clean"]
        .str.replace('"', "'", regex=False)
        .str.replace("‚Äì", "-", regex=False)
        .str.replace("–", "-", regex=False)   # en-dash
        .str.replace("—", "-", regex=False)   # em-dash
        .str.strip()
    )
    # Handle "w SGU" / "wSGU"
    df["with_sgu"] = df["Power station name clean"].str.contains("w SGU|wSGU|W SGU|SGU|W-SGU", case=False, na=False)
    df["Power station name clean"] = df["Power station name clean"].str.replace(r"-?\s*w\s*SGU|SGU|wSGU|WSGU|- W-SGU|- Solar W|Solar W|-W-", "", regex=True).str.strip()

    # Remove state suffixes like
    VALID_STATES = ["NSW", "QLD", "SA", "WA", "VIC", "TAS", "ACT", "NT"]
    state_pattern = r"\s*-\s*(" + "|".join(VALID_STATES) + r")$"
    df["Power station name clean"] = df["Power station name clean"].str.replace(state_pattern, "", regex=True, case=False).str.strip()

    # Remove any valid fuel source suffixes
    VALID_FUEL_SOURCE = ["Solar", "Wind"]
    fuel_source_pattern = r"(\s*-\s*)?(" + "|".join(VALID_FUEL_SOURCE) + r")$"
    df["Power station name clean"] = df["Power station name clean"].str.replace(fuel_source_pattern, "", regex=True, case=False)  # remove fuel

    # Remove capacity suffix like "- 1017.9kW" or "- 2 MW"
    df["Power station name clean"] = (
        df["Power station name clean"]
        .str.replace(r"[-–]\s*\d+(\.\d+)?\s*(kW|KW|mw|MW)", "", regex=True)
        .str.strip()
    )

    # Zero-fill postcodes to 4 digits
    df["Postcode"] = df["Postcode"].astype(str).str.zfill(4)

    # Normalize categorical values
    categorical_cols = ["State", "Fuel Source (s)"]
    for col in categorical_cols:
        if col in df.columns:
            df[col] = df[col].astype("category")

    # Rename Columns to snake_case
    df.columns = [col.lower().replace(" ", "_").replace(" (s)", "_").replace("(", "").replace(")", "") for col in df.columns]

    df.to_csv('data/cleaned/renewables/renewables_approved_cleaned.csv', index=False)
    print("Cleaned Renewables Approved data saved to 'data/cleaned/renewables/renewables_approved_cleaned.csv'")
    return df

def clean_renew_committed():

    df = pd.read_csv('data/raw/renewables/committed_power_stations.csv')

    # Strip whitespace in text columns
    for col in ["Project Name", "State ", "Fuel Source"]:
        df[col] = df[col].astype(str).str.strip()

    # Parse dates
    df["Committed Date (Month/Year)"] = df["Committed Date (Month/Year)"].str.strip()  # Remove leading/trailing spaces
    df["Committed Date (Month/Year)"] = pd.to_datetime(df["Committed Date (Month/Year)"], format="%b-%Y", errors="coerce")
    
    # Normalize categorical values
    categorical_cols = ["State ", "Fuel Source"]
    for col in categorical_cols:
        if col in df.columns:
            df[col] = df[col].astype("category")
    df.rename(columns={"State ": "State",
                    "Committed Date (Month/Year)":"Committed Date MM_YY"
                    }, inplace=True)


    # Rename Columns to snake_case
    df.columns = [col.lower().replace(" ", "_").replace("(", "").replace(")", "") for col in df.columns]

    df.to_csv('data/cleaned/renewables/renewables_committed_cleaned.csv', index=False)
    return df

def clean_renew_probable():
    df = pd.read_csv('data/raw/renewables/probable_power_stations.csv')

    # Strip whitespace in text columns
    for col in ["Project Name", "State ", "Fuel Source"]:
        df[col] = df[col].astype(str).str.strip()

    # Normalize categorical values
    categorical_cols = ["State ", "Fuel Source"]
    for col in categorical_cols:
        if col in df.columns:
            df[col] = df[col].astype("category")
    df.rename(columns={"State ": "State",
                    "Committed Date (Month/Year)":"Committed Date MM_YY"
                    }, inplace=True)

    # Rename Columns to snake_case
    df.columns = [col.lower().replace(" ", "_").replace("(", "").replace(")", "") for col in df.columns]

    df.to_csv('data/cleaned/renewables/renewables_probable_cleaned.csv', index=False)
    return df

def clean_datasets():
    """
    Apply cleaning to each dataset (missing values, type conversion, column renaming).
    """
    # Ensure cleaned directories exist
    os.makedirs("data/cleaned/abs", exist_ok=True)
    os.makedirs("data/cleaned/nger", exist_ok=True)
    os.makedirs("data/cleaned/renewables", exist_ok=True)

    print("Cleaning datasets...")
    abs = to_pd('data/raw/abs/abs_data.xlsx', file_type='excel')
    cleaned_abs = clean_abs_population(abs['Table 1'])
    cleaned_nger = clean_nger()
    cleaned_renew_approved = clean_renew_approved()
    cleaned_renew_committed = clean_renew_committed()
    cleaned_renew_probable = clean_renew_probable()
    return cleaned_abs, cleaned_nger, cleaned_renew_approved, cleaned_renew_committed, cleaned_renew_probable

def integrate(cleaned: dict):
    """
    Merge datasets into consolidated dataframe(s).
    Example:
    - Join NGER emissions with ABS regions
    - Add renewable stations metadata
    """
    # TODO: implement integration logic
    return pd.DataFrame()



#=== ABS - Example usage ===
# abs = to_pd('data/raw/abs/abs_data.xlsx', file_type='excel')
# cleaned_abs = clean_abs_population(abs['Table 1'])
# print(cleaned_abs.head(3))

# === NGER - Example usage ===
# combined_nger = clean_nger()
# summary = pd.DataFrame({
#     "dtype": combined_nger.dtypes,
#     "unique_count": combined_nger.nunique(),
#     "missing_count": combined_nger.isna().sum(),
#     "example_values": combined_nger.apply(lambda x: x.dropna().unique()[:3] if x.dropna().nunique() > 0 else [])
# })
# print(summary)

# print(combined_nger.isna().sum())
# # print(combined_nger.head())

# for col in combined_nger.columns:
#     print(f"\n--- {col} ---")
#     print("dtype:", combined_nger[col].dtype)
#     print("unique values:", combined_nger[col].nunique())
#     print(combined_nger[col].value_counts().head(10))  # show top 10

# === NGER Duplicate CHECK ===
# dupes = combined_nger[combined_nger.duplicated(subset=["reporting_year_end", "facility_name_clean"], keep=False)]
# dupes = dupes.sort_values(by=["facility_name_clean", "reporting_year_end"]) # sort for easier inspection
# dupes.to_csv('data/cleaned/nger/nger_duplicates.csv', index=False)

# === Renewables - Example usage ===
# 1. Approved
# rnew_approved = clean_renew_approved()
# rnew_approved_summary = pd.DataFrame({
#     "dtype": rnew_approved.dtypes,
#     "unique_count": rnew_approved.nunique(),
#     "missing_count": rnew_approved.isna().sum(),
#     "example_values": rnew_approved.apply(lambda x: x.dropna().unique()[:3] if x.dropna().nunique() > 0 else [])
# })
# print(rnew_approved_summary)

# 2. Committed
# renew_committed = clean_renew_committed()
# renew_committed_summary = pd.DataFrame({
#     "dtype": renew_committed.dtypes,
#     "unique_count": renew_committed.nunique(),
#     "missing_count": renew_committed.isna().sum()})
# print(renew_committed_summary)

# 3. Probable
# renew_probable = clean_renew_probable()
# renew_probable_summary = pd.DataFrame({
#     "dtype": renew_probable.dtypes,
#     "unique_count": renew_probable.nunique(),
#     "missing_count": renew_probable.isna().sum()})
# print(renew_probable_summary)

