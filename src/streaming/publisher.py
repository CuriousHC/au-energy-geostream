"""Task 1 data retrieval utilities for the OpenElectricity pipeline."""

from __future__ import annotations

import re
import os
import sys
import time
import json
from pathlib import Path
from functools import lru_cache
from typing import Dict, List, Optional, Set, Tuple
from difflib import SequenceMatcher
import pandas as pd
import requests
import fnmatch
import paho.mqtt.client as mqtt
import geopandas as gpd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

# Make `src/` importable (for the shared `common` package) and run relative
# data paths from the repository root, regardless of the caller's CWD.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.chdir(Path(__file__).resolve().parents[2])

from common import config

# OpenElectricity API key (set OPENELECTRICITY_API_KEY in .env).
API_KEY = config.OPENELECTRICITY_API_KEY

API_BASE_URL = "https://api.openelectricity.org.au/v4"
REQUEST_TIMEOUT = 30
API_AUTH_SCHEME = "Bearer"
TEMP_OPERATING_FACILITIES_OUTPUT_CSV = "data/streaming/raw/facilities_operating_temp.csv"
FINAL_OPERATING_FACILITIES_OUTPUT_CSV = "data/streaming/integrated/facilities_operating_final.csv"
BATCH_SIZE = 110  # Number of facilities to process per batch
MAX_BATCHES = 4   # 0 means process all batches
START_DATE_DEFAULT = "2025-10-01T00:00:00"
END_DATE_DEFAULT = "2025-10-08T00:00:00"
INTERVAL_DEFAULT = "5m"
POWER_OUTPUT_CSV = "data/streaming/raw/facility_power_all.csv"
EMISSIONS_OUTPUT_CSV = "data/streaming/raw/facility_emissions_all.csv"
COMBINED_OUTPUT_CSV = "data/streaming/integrated/facility_integrated.csv"
PRICE_OUTPUT_CSV= "data/streaming/raw/market_price_data.csv"
DEMAND_OUTPUT_CSV= "data/streaming/raw/market_demand_data.csv"
MARKET_OUTPUT_CSV= "data/streaming/integrated/network_market_data.csv"
FACILITY_CONSOLIDATED_CSV = "data/streaming/integrated/facility_consolidated.csv"

# Batch-stage DB connection parameters (the shared `energy_db`)
ASSGN_1_FACILITY_CSV = "data/streaming/raw/facilities_assignment1_db.csv"

# MQTT Configuration (from shared config)
MQTT_BROKER = config.MQTT_BROKER
MQTT_PORT = config.MQTT_PORT
MQTT_TOPIC = config.MQTT_TOPIC
PUBLISH_DELAY_S = 0.1
REPLAY_WAIT_S = 60

# ==== TASK 1 - Data Retrieval ====
# 1. Assignment 1 Data Retrieval and Caching
# 2. Open Electricity platform using its REST API to retrieve historical data for NEM facilities.
## per-facility power generated (5 min interval)
## per-facility CO2 emissions (5 min interval)
## optional: per-market price and demand (5 min interval)

def create_db_engine() -> Engine:
    """Create and return an SQLAlchemy engine for the shared `energy_db`."""
    engine = create_engine(config.db_url(), echo=False)
    return engine

def retrieve_assignment_1_db_facility_fact_table(engine: Engine) -> pd.DataFrame:
    """
    Retrieve the facility fact table from assignment 1 database as a DataFrame and cache it as a CSV.
    Also transform geometry to lon/lat columns to stay consistent with the API data.
    """
    # Query to get facilities in the NEM with their geometries.
    query = '''SELECT * FROM facilities
        WHERE facility_id  IN (
                SELECT facility_id 
                FROM nger_emissions_generation
                WHERE grid = 'NEM');'''
    
    with engine.connect() as connection:
        gdf = gpd.read_postgis(query, con=connection, geom_col="geometry")
        # Ensure coordinates are in WGS84 and split into lon/lat columns.
    gdf = gdf.to_crs("EPSG:4326")
    # Extract longitude and latitude from geometry
    gdf["lat"] = gdf.geometry.y
    gdf["lon"] = gdf.geometry.x
    df = pd.DataFrame(gdf.drop(columns="geometry"))
    # save to csv for caching
    df.to_csv(ASSGN_1_FACILITY_CSV, index=False)
    print(f"[INFO] Retrieved and Saved Assignment 1 facility fact table to {ASSGN_1_FACILITY_CSV}.")
    return df

def get_nem_facilities(api_key: str) -> List[Dict[str, str]]:
    """Fetch the list of operational NEM facilities from the API.
    Args:
    api_key: The bearer token used for authorization.

    Returns:
    A list of facility metadata dictionaries (includes code, name, type, etc.).
    """
    # Construct the request to fetch facilities.
    url = f"{API_BASE_URL}/facilities/"
    headers = {"Authorization": f"{API_AUTH_SCHEME} {api_key}"}
    params = {"network_id": "NEM"}

    try:
        # Request the full list of operational facilities in the NEM.
        response = requests.get(url, headers=headers, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except requests.RequestException as exc:
        # Surface additional context from the API response when available.
        detail = ""
        if getattr(exc, "response", None) is not None:
            try:
                detail_payload = exc.response.json()
                if isinstance(detail_payload, dict):
                    detail = detail_payload.get("message") or repr(detail_payload)
                else:
                    detail = repr(detail_payload)
            except ValueError:
                detail = exc.response.text
        message = f"Failed to retrieve facilities: {exc}"
        if detail:
            message += f" | API response: {detail}"
        raise RuntimeError(message) from exc

    try:
        # Convert the response into a Python object for parsing.
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("Facilities response was not valid JSON.") from exc

    facilities_raw = payload.get("data") if isinstance(payload, dict) else payload
    facilities: List[Dict[str, str]] = []
    for entry in facilities_raw:
        code = entry.get("code")
        name = entry.get("name")
        if code and name:
            entry_copy = entry.copy()
            location = entry_copy.get("location") or {}
            entry_copy["location_lat"] = location.get("lat")
            entry_copy["location_lng"] = location.get("lng")
            entry_copy.pop("location", None)
            facilities.append(entry_copy)
    return facilities

def filter_operational_facilities(
    facilities: List[Dict[str, str]],
) -> List[Dict[str, str]]:
    """Keep facilities that have at least one operating unit."""
    filtered: List[Dict[str, str]] = []
    for facility in facilities:
        units = facility.get("units") or []
        for unit in units:
            status = (unit.get("status_id") or "").upper()
            if status == "OPERATING":  # Only include facilities with operating units.
                filtered.append(facility)
                break
    return filtered

def filter_dispatch_type_facilities_and_save(
    facilities: List[Dict[str, str]],
    output_path: str = TEMP_OPERATING_FACILITIES_OUTPUT_CSV,
) -> None:
    """
    Filter out bidirectional and load units and save operating units to CSV.
    Bidirectional units are those that can both generate and consume power
    and Load units are those that only consume power.
    """
    records: List[Dict[str, object]] = []

    for facility in facilities:
        base = {
            "facility_code": facility.get("code"),
            "facility_name": facility.get("name"),
            "network_region": facility.get("network_region"),
            "network_id": facility.get("network_id"),
            "location_lat": facility.get("location_lat"),
            "location_lng": facility.get("location_lng"),
            "created_at": facility.get("created_at"),
            "updated_at": facility.get("updated_at"),
        }
        units = facility.get("units") or []

        operating_units = []
        for unit in units:
            status = (unit.get("status_id") or "").upper()
            dispatch_type = (
                unit.get("dispatch_type")
                or unit.get("dispatchType")
                or ""
            ).upper()
            if status != "OPERATING":
                continue
            if dispatch_type == "BIDIRECTIONAL" or dispatch_type == "LOAD":
                continue
            operating_units.append(unit)

        if not operating_units:
            continue

        for unit in operating_units:
            record = base.copy()
            record.update({f"unit_{key}": value for key, value in unit.items()})
            records.append(record)
    pd.DataFrame(records).to_csv(output_path, index=False)
    print(f"[INFO] Saved operating units to {output_path}.")

def get_facility_data(
    facility_code: str,
    metric_id: str,
    date_start: str,
    date_end: str,
    interval: str,
) -> pd.DataFrame:
    """Fetch metric data for a single facility."""
    headers = {"Authorization": f"{API_AUTH_SCHEME} {API_KEY}"}
    params = {
        "facility_code": facility_code,
        "metrics": metric_id,
        "date_start": date_start,
        "date_end": date_end,
        "interval": interval,
    }
    url = f"{API_BASE_URL}/data/facilities/NEM"
    try:
        response = requests.get(url, headers=headers, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except requests.HTTPError as exc:
        print(f"[WARN] {metric_id} request failed for {facility_code}: {exc}")
        return pd.DataFrame()
    data = response.json()
    response_meta = data.get("data") if isinstance(data, dict) else data
    if not isinstance(response_meta, list):
        return pd.DataFrame()

    flattened_rows: List[Dict[str, object]] = []
    for meta in response_meta:
        network_code = meta.get("network_code")
        metric = meta.get("metric")
        unit = meta.get("unit")
        interval = meta.get("interval")
        network_offset = meta.get("network_timezone_offset")
        groupings = meta.get("groupings") or []
        results = meta.get("results") or []

        for series in results:
            series_name = series.get("name")
            series_start = series.get("date_start")
            series_end = series.get("date_end")
            columns_meta = series.get("columns") or {}
            points = series.get("data") or []

            for point in points:
                timestamp = point[0] if len(point) > 0 else None
                value = point[1] if len(point) > 1 else None
                if metric == "emissions":
                    row = {
                        "facility_code": facility_code,
                        "network_code": network_code,
                        "unit_code": columns_meta.get("unit_code"),
                        "series_name": series_name,
                        "timestamp": timestamp,
                        "emission_metric": metric,
                        "emission_value_t": value,
                        "emission_unit": unit,
                        "interval": interval,
                        "series_start": series_start,
                        "series_end": series_end,
                        "network_timezone_offset": network_offset
                    }
                elif metric == "power":
                    row = {
                        "facility_code": facility_code,
                        "network_code": network_code,
                        "unit_code": columns_meta.get("unit_code"),
                        "series_name": series_name,
                        "timestamp": timestamp,
                        "power_metric": metric,
                        "power_value_MW": value,
                        "power_unit": unit,
                        "interval": interval,
                        "series_start": series_start,
                        "series_end": series_end,
                        "network_timezone_offset": network_offset
                    }
                flattened_rows.append(row)

    return pd.DataFrame(flattened_rows)

def get_facility_data_power(
    facility_code: str,
    date_start: str = START_DATE_DEFAULT,
    date_end: str = END_DATE_DEFAULT,
    interval: str = INTERVAL_DEFAULT,
) -> pd.DataFrame:
    """Convenience wrapper to fetch power data for a facility."""
    return get_facility_data(
        facility_code=facility_code,
        metric_id="power",
        date_start=date_start,
        date_end=date_end,
        interval=interval
    )

def get_facility_data_emissions(
    facility_code: str,
    date_start: str = START_DATE_DEFAULT,
    date_end: str = END_DATE_DEFAULT,
    interval: str = INTERVAL_DEFAULT,
) -> pd.DataFrame:
    """Convenience wrapper to fetch emissions data for a facility."""
    return get_facility_data(
        facility_code=facility_code,
        metric_id="emissions",
        date_start=date_start,
        date_end=date_end,
        interval=interval
    )

def get_nem_market_data(
    metric_id: str,
    network_region: str,
    date_start: Optional[str] = START_DATE_DEFAULT,
    date_end: Optional[str] = END_DATE_DEFAULT,
    interval: Optional[str] = INTERVAL_DEFAULT,
) -> pd.DataFrame:
    """Fetch market-wide metric data for the NEM."""
    headers = {"Authorization": f"{API_AUTH_SCHEME} {API_KEY}"}
    params = {
        "network_id": "NEM",
        "metrics": metric_id,
        "date_start": date_start,
        "date_end": date_end,
        "interval": interval,
        "primary_grouping": "network_region",
        "network_region": network_region
    }
    url = f"{API_BASE_URL}/market/network/NEM"
    try:
        response = requests.get(url, headers=headers, params=params, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except requests.HTTPError as exc:
        print(f"[WARN] {metric_id} market request failed: {exc}")
        return pd.DataFrame()
    data = response.json()
    response_meta = data.get("data") if isinstance(data, dict) else data
    if not isinstance(response_meta, list):
        return pd.DataFrame()

    flattened_rows: List[Dict[str, object]] = []

    for meta in response_meta:
        network_code = meta.get("network_code")
        metric = meta.get("metric")
        unit = meta.get("unit")
        interval = meta.get("interval")
        network_offset = meta.get("network_timezone_offset")
        results = meta.get("results") or []

        for series in results:
            series_name = series.get("name").split("_")[-1]
            if series_name.endswith("1"):
                series_name = series_name[:-1] # e.g. "price_NSW1" -> "NSW"
            series_start = series.get("date_start")
            series_end = series.get("date_end")
            points = series.get("data") or []

            for point in points:
                timestamp = point[0] if len(point) > 0 else None
                value = point[1] if len(point) > 1 else None
                if metric == "price":
                    row = {
                        "network_code": network_code,
                        "network_region": series_name,
                        "timestamp": timestamp,
                        "price_metric": metric,
                        "price_value_$_MWh": value,
                        "price_unit": unit,
                        "interval": interval,
                        "series_start": series_start,
                        "series_end": series_end,
                        "network_timezone_offset": network_offset
                    }
                elif metric == "demand":
                    row = {
                        "network_code": network_code,
                        "network_region": series_name,
                        "timestamp": timestamp,
                        "demand_metric": metric,
                        "demand_value_MW": value,
                        "demand_unit": unit,
                        "interval": interval,
                        "series_start": series_start,
                        "series_end": series_end,
                        "network_timezone_offset": network_offset
                    }
                flattened_rows.append(row)

    return pd.DataFrame(flattened_rows)

def combine_batch_files(prefix, output_filename):
    """
    Finds all CSVs with a given prefix in the 'data/raw/' directory,
    combines them, saves to a final file, and deletes the originals.
    """
    print(f"[INFO] Combining all files with prefix '{prefix}'...")
    
    raw_data_dir = "data/streaming/raw/"
    file_pattern = f"{prefix}_*.csv"
    batch_files = []

    if not os.path.isdir(raw_data_dir):
        print(f"[WARN] Directory not found: {raw_data_dir}")
        return

    try:
        all_files_in_dir = os.listdir(raw_data_dir)
        matching_filenames = fnmatch.filter(all_files_in_dir, file_pattern)
        batch_files = [os.path.join(raw_data_dir, f) for f in matching_filenames]
    except Exception as e:
        print(f"[ERROR] Failed to list files in directory: {e}")
        return
    if not batch_files:
        print(f"[WARN] No batch files found with pattern '{file_pattern}' in {raw_data_dir}.")
        return
    df_list = []
    for f in batch_files:
        try:
            df_list.append(pd.read_csv(f))
        except pd.errors.EmptyDataError:
            print(f"[WARN] Skipping empty file: {f}")
        except Exception as e:
            print(f"[ERROR] Failed to read {f}: {e}")

    if not df_list:
        print(f"[ERROR] No data to combine.")
        return
    combined_data = pd.concat(df_list, ignore_index=True)
    combined_data.to_csv(output_filename, index=False)
    print(f"[INFO] Successfully combined {len(batch_files)} batch files into {output_filename}.")
    for f in batch_files:
        os.remove(f)
    print(f"[INFO] Cleaned up {len(batch_files)} batch files.")

def task1_data_retrieval() -> None:
    """Entry point for Task 1 batch data retrieval.
    Major actions:
    # Retrieve and cache the Assignment 1 facility fact table (with facility geometry data point transformation).
    # Retrieve the full list of operational NEM facilities and filter to those with operating units.
    # Retrieve power and emissions data for each facility in batches to avoid overwhelming the API and combine into single files.
    # Retrieve market price and demand data.
    """

    # Retrieve and cache the Assignment 1 facility fact table.
    retrieve_assignment_1_db_facility_fact_table(create_db_engine())
    print(f"[INFO] Retrieved facility data from Assignment 1 database and saved to {ASSGN_1_FACILITY_CSV}.")
    
    # Retrieve the full list of operational NEM facilities.
    facilities = get_nem_facilities(API_KEY)
    print(f"[INFO] Retrieved {len(facilities)} operational facilities from the NEM.")
    operating_facilities = filter_operational_facilities(facilities)
    print(f"[INFO] Filtered to {len(operating_facilities)} facilities with operating units.")
    filter_dispatch_type_facilities_and_save(operating_facilities)
    
    # Retrieve power and emissions data for each facility in batches.
    # Process facilities in batches to avoid overwhelming the API.
    # read facilities_operating.csv to get the list of unique operating facilities codes
    operating_facility_codes = pd.read_csv(TEMP_OPERATING_FACILITIES_OUTPUT_CSV)["facility_code"].unique()

    # Iterate over each operating facility and retrieve data by batch.
    for batch_index, start in enumerate(range(0, len(operating_facility_codes), BATCH_SIZE), start=1):
        if MAX_BATCHES > 0 and batch_index > MAX_BATCHES:
            print(f"[INFO] Reached maximum batch limit of {MAX_BATCHES}. Stopping.")
            break
        end = start + BATCH_SIZE
        batch_facilities = operating_facility_codes[start:end]
        print(f"[INFO] Processing batch {batch_index}: facilities {start} to {end - 1}.")

        # Use batch-specific lists to hold DataFrames
        batch_power_frames = []
        batch_emissions_frames = []
        
        for facility in batch_facilities:
            power_df = get_facility_data_power(facility)
            if not power_df.empty:
                batch_power_frames.append(power_df)

            emissions_df = get_facility_data_emissions(facility)
            if not emissions_df.empty:
                batch_emissions_frames.append(emissions_df)

        # Combine all retrieved data into single DataFrames.
        # Power data
        if batch_power_frames:
            batch_power_data = pd.concat(batch_power_frames, ignore_index=True)
            batch_power_data.to_csv(f"data/streaming/raw/facility_power_batch_{batch_index}.csv", index=False)
            print(f"[INFO] Saved combined power data to facility_power_batch_{batch_index}.csv.")
        else:
            print(f"[WARN] No power data retrieved for batch {batch_index}.")

        # Emissions data
        if batch_emissions_frames:
            batch_emissions_data = pd.concat(batch_emissions_frames, ignore_index=True)
            batch_emissions_data.to_csv(f"data/streaming/raw/facility_emissions_batch_{batch_index}.csv", index=False)
            print(f"[INFO] Saved combined emissions data to facility_emissions_batch_{batch_index}.csv.")
        else:
            print(f"[WARN] No emissions data retrieved for batch {batch_index}.")

        print("[INFO] Stage 1 complete. All batch files saved.")

    # Combine all batch files into final output files
    combine_batch_files("facility_power_batch", POWER_OUTPUT_CSV)
    combine_batch_files("facility_emissions_batch", EMISSIONS_OUTPUT_CSV)

    # Get market price and demand data
    power_frames = []
    emissions_frames = []
    network_region = ["NSW1", "VIC1", "QLD1", "SA1", "TAS1"]
    for region in network_region:
        market_price_df = get_nem_market_data(metric_id="price", network_region=region)
        power_frames.append(market_price_df)
        market_demand_df = get_nem_market_data(metric_id="demand", network_region=region)
        emissions_frames.append(market_demand_df)
    if power_frames:
        power_frames = pd.concat(power_frames, ignore_index=True)
        power_frames.to_csv(PRICE_OUTPUT_CSV, index=False)
        print(f"[INFO] Saved market price data to {PRICE_OUTPUT_CSV}.")
    if emissions_frames:
        emissions_frames = pd.concat(emissions_frames, ignore_index=True)
        emissions_frames.to_csv(DEMAND_OUTPUT_CSV, index=False)
        print(f"[INFO] Saved market demand data to {DEMAND_OUTPUT_CSV}.")

# ==== TASK 2 - Preprocessing, Integration and Materialization/Caching ====
# 1. Preprocess and Integrate per-facility power and emissions data into a single DataFrame cached as CSV.
# 2. Preprocess and Integrate market price and demand data into a single DataFrame cached as CSV.
# 3. Preprocess and Integrate assignment 1 facility fact table with OpenElectricity operating facility data stored in the same DB as Assignment 1.

def merge_power_emissions(
    power_df: pd.DataFrame,
    emissions_df: pd.DataFrame,
) -> pd.DataFrame:
    """Merge power and emissions DataFrames on facility code and timestamp."""
    merged_df = pd.merge(
        power_df,
        emissions_df,
        on=["facility_code", "timestamp", "unit_code", "network_code",
            "interval", "series_start", "series_end", "network_timezone_offset"],
        # add "power_value""power_unit" and "emission_value""emission_unit"
        how="outer",
        suffixes=("_power", "_emissions")
    )
    # Reorder columns for clarity.
    columns_order = [
        "facility_code", "network_code", "unit_code", "timestamp",
        "power_value_MW", "emission_value_t"
    ]
    merged_df = merged_df[columns_order]
    return merged_df

def merge_market_data(market_price_df: pd.DataFrame, market_demand_df: pd.DataFrame) -> pd.DataFrame:
    """Merge market price and demand DataFrames on timestamp."""
    merged_df = pd.merge(
        market_price_df,
        market_demand_df,
        on=["network_code", "network_region", "timestamp", "interval",
            "series_start", "series_end", "network_timezone_offset"],
        how="outer",
        suffixes=("_price", "_demand")
    )
    # Reorder columns for clarity.
    columns_order = [
        "network_code", "network_region", "timestamp",
        "price_value_$_MWh", "demand_value_MW"
    ]
    merged_df = merged_df[columns_order]
    return merged_df

def merge_operating_facilities_with_assignment1(
    operating_facilities_df: pd.DataFrame,
    assignment1_facilities_df: pd.DataFrame,
    name_match_threshold: float = 0.85,
) -> Tuple[pd.DataFrame, Dict[str, int]]:
    """
    Merge operating facilities with Assignment 1 facilities to improve location accuracy.

    Args:
        operating_facilities_df: Facility/unit rows exported from the OpenElectricity API.
        assignment1_facilities_df: Facility rows from the Assignment 1 fact table (with lon/lat).
        output_path: Where to persist the merged operating facilities data.
        name_match_threshold: Minimum fuzzy ratio (0-1) required to accept a name match.
        coordinate_tolerance: Maximum absolute difference in degrees allowed when adopting
            Assignment 1 coordinates; larger deviations keep the original coordinates.

    Returns:
        A tuple containing the merged DataFrame and a dictionary summarising replacements.
    """
    _NON_ALNUM = re.compile(r"[^a-z0-9]")
    _STATE_TOKEN = re.compile(r"([A-Za-z]+)")
    _COMMON_SUFFIXES = [
        "remote community solar farm","lgf power station", "csm power station","hydro power station",
        "green power hub","wcmg power station","gas power station","renewable energy facility", "thermal power station",
        "power station", "power project","solar farm","wind farm","hydro power station","bess","mount",
        "gas turbine","generation facility","generation","operations","station","facility","battery",
        "project","power","solar","wind","hydro","plant","peaking"
        "farm","pty ltd","p/l","ltd","inc","corp","energy",
        "stage 1","stage 2","stage 3","stage","sf","wf","Ii", "one", "two", "three"
    ]
    _FUELTECH_CATEGORY_MAP: Dict[str, Tuple[Optional[str], Optional[str]]] = {
        "battery_discharging": ("Battery", None),
        "battery_charging": ("Battery", None),
        "battery": ("Battery", None),
        "bioenergy_biogas": ("Bioenergy", "Biogas"),
        "bioenergy_biomass": ("Bioenergy", "Biomass"),
        "coal_brown": ("Coal", "Brown"),
        "coal_black": ("Coal", "Black"),
        "distillate": ("Distillate", None),
        "gas_wcmg": ("Gas", "Waste Coal Mine"),
        "gas_ocgt": ("Gas", "Open Cycle Gas Turbine"),
        "gas_recip": ("Gas", "Reciprocating"),
        "gas_ccgt": ("Gas", "Combined Cycle Gas Turbine"),
        "gas_steam": ("Gas", "Steam"),
        "hydro": ("Hydro", None),
        "pumps": ("Pumps", None),
        "solar_utility": ("Solar", None),
        "wind": ("Wind", None),
    }

    def normalize_facility_name(name: Optional[str]) -> str:
        """Return a simplified version of a facility name for fuzzy comparisons."""
        if not isinstance(name, str):
            return ""

        cleaned = name.lower().strip()
        for suffix in _COMMON_SUFFIXES:
            cleaned = cleaned.replace(suffix, "")
        cleaned = _NON_ALNUM.sub("", cleaned)
        return cleaned

    def _extract_state_code(value: Optional[str]) -> str:
        """Best-effort extraction of an Australian state code from a region string."""
        if not isinstance(value, str):
            return ""
        match = _STATE_TOKEN.match(value.strip())
        if not match:
            return ""
        token = match.group(1).upper()
        # Normalise common variants (e.g. NSW1 -> NSW, VIC1 -> VIC)
        if token.endswith("1"):
            token = token[:-1]
        if token == "QLD":
            return "QLD"
        if token == "NSW":
            return "NSW"
        if token == "VIC":
            return "VIC"
        if token == "SA":
            return "SA"
        if token == "TAS":
            return "TAS"
        if token == "WA":
            return "WA"
        if token == "NT":
            return "NT"
        # Default to first three characters to cover regional variants like "NSW1"
        return token[:3]

    def _map_fueltech_categories(value: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
        """Return (cat1, cat2) for a given fueltech identifier."""
        if not isinstance(value, str):
            return (None, None)
        key = value.strip().lower()
        return _FUELTECH_CATEGORY_MAP.get(key, (None, None))

    # Make copies to avoid modifying the original DataFrames.
    operating_df = operating_facilities_df.copy()
    assign_df = assignment1_facilities_df.copy()
    # Prepare columns for matching network region = state code.
    if "network_region" in operating_df.columns:
        region_series = operating_df["network_region"]
    else:
        region_series = pd.Series([None] * len(operating_df), index=operating_df.index)
    operating_df["__state_code"] = region_series.apply(_extract_state_code)
    operating_df["network_region"] = operating_df["__state_code"].where(
        operating_df["__state_code"] != "", region_series
    )
    # Extract fueltech categories to category 1 and category 2.
    if "unit_fueltech_id" in operating_df.columns:
        fueltech_series = operating_df["unit_fueltech_id"]
    else:
        fueltech_series = pd.Series([None] * len(operating_df), index=operating_df.index)
    mapped_fueltech = fueltech_series.apply(_map_fueltech_categories)
    operating_df["fueltech_category_1"] = mapped_fueltech.apply(lambda cats: cats[0])
    operating_df["fueltech_category_2"] = mapped_fueltech.apply(lambda cats: cats[1])

    assign_df["__state_code"] = assign_df.get("state", "").astype(str).str.strip().str.upper()
    assign_df["__name_norm"] = assign_df.get("facility", "").apply(normalize_facility_name)

    match_stats: Dict[str, object] = {
        "facilities_matched": 0,
        "rows_updated": 0,
        "rows_updated_by_state": {},
    }

    matched_facilities: Set[str] = set()

    # Group operating facilities by name and attempt to find the best match in Assignment 1 data.
    for facility_name, group in operating_df.groupby("facility_name", sort=False):
        if facility_name in "Collector":
            continue
        # Normalize the operating facility name for matching.
        normalized_name = normalize_facility_name(facility_name)
        if not normalized_name:
            continue
        
        # Filter Assignment 1 candidates by state code if available.
        state_candidates = assign_df
        state_code = group["__state_code"].dropna().unique()
        if state_code.size == 1 and state_code[0]:
            state_candidates = assign_df[assign_df["__state_code"] == state_code[0]]
            if state_candidates.empty:
                state_candidates = assign_df

        # Find the best fuzzy match among the candidates.
        best_score = 0.0
        best_candidate = None
        for _, candidate in state_candidates.iterrows():
            candidate_name = candidate["__name_norm"]
            if not candidate_name:
                continue
            score = SequenceMatcher(None, normalized_name, candidate_name).ratio()
            if score > best_score:
                best_score = score
                best_candidate = candidate

        if best_candidate is None or best_score < name_match_threshold:
            continue
        try:
            candidate_lon = float(best_candidate.get("lon"))
            candidate_lat = float(best_candidate.get("lat"))
        except (TypeError, ValueError):
            continue
        # Update operating facility rows with the matched Assignment 1 coordinates.
        operating_df.loc[group.index, "location_lng"] = candidate_lon
        operating_df.loc[group.index, "location_lat"] = candidate_lat
        operating_df.loc[group.index, "assignment1_match_score"] = round(best_score, 4)
        operating_df.loc[group.index, "facility_id"] = best_candidate.get("facility_id")
        operating_df.loc[group.index, "assignment1_facility_name"] = best_candidate.get("facility")
        
        matched_facilities.add(facility_name)
        state_key = group["__state_code"].iloc[0] or "UNKNOWN"
        per_state = match_stats["rows_updated_by_state"].setdefault(state_key, 0)
        match_stats["rows_updated_by_state"][state_key] = per_state + len(group.index)
        match_stats["rows_updated"] += len(group.index)

    match_stats["facilities_matched"] = len(matched_facilities)

    # Remove the irrelevant facility (e.g. West Illawarra Leagues Club and St George Leagues Club)
    operating_df = operating_df[~operating_df["facility_name"].str.contains("Leagues Club", case=False, na=False)]
    # Remove the irrelevant state code column.
    operating_df = operating_df[~operating_df["__state_code"].str.contains("WEM", case=False, na=False)]

    # Clean up temporary columns.
    operating_df = operating_df.drop(columns=["__state_code"], errors="ignore")
    assign_df.drop(columns=["__state_code", "__name_norm"], inplace=True, errors="ignore")

    target_columns = [
        "facility_code","facility_name","network_region",
        "network_id","location_lat","location_lng",
        "created_at","updated_at",
        "unit_code","unit_fueltech_id","fueltech_category_1","fueltech_category_2",
        "unit_capacity_registered","unit_capacity_maximum",
        "unit_dispatch_type","unit_created_at","unit_updated_at","facility_id",
        "assignment1_match_score","assignment1_facility_name",
    ]
    for col in target_columns:
        if col not in operating_df.columns:
            operating_df[col] = None
    operating_df = operating_df[target_columns]

    return operating_df, match_stats

def store_merged_operating_facility_data(engine: Engine, df: pd.DataFrame) -> None:
    """
    Persist the merged operating facility data to the database.

    Creates the target table with the expected schema (if needed), clears existing rows,
    and writes the selected columns from the provided DataFrame.
    """
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS facilities_operating (
        facility_code VARCHAR(50) NOT NULL,
        facility_name VARCHAR(200),
        network_region VARCHAR(10),
        network_id VARCHAR(10),
        location_lat DECIMAL(10, 8),
        location_lng DECIMAL(11, 8),
        created_at TIMESTAMP,
        updated_at TIMESTAMP,
        unit_code VARCHAR(50) NOT NULL,
        unit_fueltech_id VARCHAR(50),
        fueltech_category_1 VARCHAR(50),
        fueltech_category_2 VARCHAR(50),
        unit_capacity_registered DECIMAL(10, 2),
        unit_capacity_maximum DECIMAL(10, 2),
        unit_dispatch_type VARCHAR(50),
        unit_created_at TIMESTAMP,
        unit_updated_at TIMESTAMP,
        facility_id INTEGER,
        PRIMARY KEY (facility_code, unit_code)
    );
    """

    target_columns = [
        "facility_code","facility_name","network_region",
        "network_id","location_lat","location_lng", 
        "created_at","updated_at",
        "unit_code","unit_fueltech_id","fueltech_category_1","fueltech_category_2",
        "unit_capacity_registered","unit_capacity_maximum",
        "unit_dispatch_type","unit_created_at","unit_updated_at","facility_id",
    ]

    prepared_df = df.copy()
    if "assignment1_facility_id" in prepared_df.columns and "facility_id" not in prepared_df.columns:
        prepared_df = prepared_df.rename(columns={"assignment1_facility_id": "facility_id"})
    for column in target_columns:
        if column not in prepared_df.columns:
            prepared_df[column] = None
    prepared_df = prepared_df[target_columns]

    with engine.begin() as connection:
        connection.execute(text(create_table_sql))
        connection.execute(text("DELETE FROM facilities_operating;"))
        prepared_df.to_sql(
            "facilities_operating",
            con=connection,
            if_exists="append",
            index=False,
            method="multi",
            chunksize=1000,
        )

    print("[INFO] Stored merged operating facilities into facilities_operating table.")

def task2_data_integration() -> None:
    """Entry point for Task 2 data integration."""

    # Merge Assignment 1 facility data with temporary operating facilities data and store in DB.
    assignment1_facilities_df = pd.read_csv(ASSGN_1_FACILITY_CSV)
    temp_operating_facilities_df = pd.read_csv(TEMP_OPERATING_FACILITIES_OUTPUT_CSV)
    final_operating_facilities_df, match_stats = merge_operating_facilities_with_assignment1(
        temp_operating_facilities_df,
        assignment1_facilities_df
    )
    final_operating_facilities_df.to_csv(FINAL_OPERATING_FACILITIES_OUTPUT_CSV, index=False)
    print(f"[INFO] {match_stats['facilities_matched']} facilities ({match_stats['rows_updated']} rows) updated using Assignment 1 coordinates.")
    store_merged_operating_facility_data(create_db_engine(), final_operating_facilities_df)
    
    # Merge power and emissions data into a single DataFrame.
    power_data_all = pd.read_csv(POWER_OUTPUT_CSV)
    emissions_data_all = pd.read_csv(EMISSIONS_OUTPUT_CSV)
    combined_data = merge_power_emissions(power_data_all, emissions_data_all)
    combined_data.to_csv(COMBINED_OUTPUT_CSV, index=False)
    print(f"[INFO] Saved combined power and emissions data to {COMBINED_OUTPUT_CSV}.")

    # Merge market data into the combined DataFrame.
    market_price_df = pd.read_csv(PRICE_OUTPUT_CSV)
    market_demand_df = pd.read_csv(DEMAND_OUTPUT_CSV)
    market_data_combined = merge_market_data(market_price_df, market_demand_df)
    market_data_combined.to_csv(MARKET_OUTPUT_CSV, index=False)
    print(f"[INFO] Saved combined market data to {MARKET_OUTPUT_CSV}.")

def remove_unchanged_logs(df: pd.DataFrame) -> pd.DataFrame:
    """
    Remove rows where the power and emissions values have not changed from the previous timestamp.
    """
    df_sorted = df.sort_values(['facility_code', 'unit_code', 'timestamp'])
    df_filtered = df_sorted.loc[
        (df_sorted['power_value_MW'].diff() != 0) |
        (df_sorted['emission_value_t'].diff() != 0) |
        (df_sorted['facility_code'] != df_sorted['facility_code'].shift()) |
        (df_sorted['unit_code'] != df_sorted['unit_code'].shift())
    ]
    return df_filtered

def remove_market_unchanged_logs(df: pd.DataFrame) -> pd.DataFrame:
    """
    Remove rows where the market price and demand values have not changed from the previous timestamp.
    """
    df_sorted = df.sort_values(['network_region', 'timestamp'])
    df_filtered = df_sorted.loc[
        (df_sorted['price_value_$_MWh'].diff() != 0) |
        (df_sorted['demand_value_MW'].diff() != 0) |
        (df_sorted['network_region'] != df_sorted['network_region'].shift())
    ]
    return df_filtered

def prepare_stream_data() -> None:
    """
    Creates a pre-joined and sorted CSV that's ready for MQTT publishing.
    """
    print("[INFO] Consolidating facility data with metadata...")
    
    # Load the integrated facility data (power + emissions)
    facility_data = pd.read_csv(COMBINED_OUTPUT_CSV)
    print(f"[INFO] Loaded {len(facility_data)} rows of facility data.")

    facility_data = remove_unchanged_logs(facility_data)
    print(f"[INFO] After removing unchanged logs, {len(facility_data)} rows remain.")
    
    # Load facility metadata
    facility_metadata = pd.read_csv(FINAL_OPERATING_FACILITIES_OUTPUT_CSV)
    
    # Select only the columns we need from metadata
    metadata_cols = [
        'facility_code', 'facility_name', 'network_region', 
        'location_lat', 'location_lng',
        'unit_code', 'unit_fueltech_id', 'fueltech_category_1',
        'unit_capacity_registered', 'unit_capacity_maximum',
        'unit_created_at', 'unit_updated_at'
    ]
    facility_metadata = facility_metadata[metadata_cols]
    
    # Merge facility data with metadata
    consolidated_data = facility_data.merge(
        facility_metadata, 
        on=['facility_code', 'unit_code'], 
        how='left'
    )
    
    # Sort by timestamp, facility_code, unit_code for ordered event streaming
    consolidated_data = consolidated_data.sort_values(['timestamp', 'facility_code', 'unit_code'])
    
    # Save to CSV
    consolidated_data.to_csv(FACILITY_CONSOLIDATED_CSV, index=False)
    print(f"[INFO] Saved consolidated facility data to {FACILITY_CONSOLIDATED_CSV}.")
    print(f"[INFO] Total rows: {len(consolidated_data)}")

# ==== TASK 3 - Data Publishing via MQTT ====

def publish_data_stream(replay: bool = True) -> None:
    """
    Stream facility and market data to MQTT broker directly from CSV files.
    Publishes messages in event time order with 0.1s delay between messages.
    
    Args:
        replay: If True, continuously replay the data stream after REPLAY_WAIT_S seconds.
    """
    print(f"[INFO] Connecting to MQTT broker at {MQTT_BROKER}:{MQTT_PORT}...")
    
    # Create and connect MQTT client
    client = mqtt.Client()
    try:
        client.connect(MQTT_BROKER, MQTT_PORT, 60)
        client.loop_start()  
        print(f"[INFO] Connected to MQTT broker successfully.")
    except Exception as e:
        print(f"[ERROR] Failed to connect to MQTT broker: {e}")
        return
    
    try:
        loop_count = 0
        while True:
            loop_count += 1
            print(f"\n[INFO] Starting data stream (Loop #{loop_count})...")
            
            # Load consolidated facility data 
            facility_df = pd.read_csv(FACILITY_CONSOLIDATED_CSV)
            
            # Load market data
            market_df = pd.read_csv(MARKET_OUTPUT_CSV)
            market_df = remove_market_unchanged_logs(market_df)
            market_df = market_df.sort_values('timestamp')
            
            # Get unique timestamps from facility data (for event time ordering)
            unique_timestamps = facility_df['timestamp'].unique()
            
            message_count = 0
            
            # Stream data for each timestamp
            for timestamp in unique_timestamps:
                # Publish market data for this timestamp
                market_at_time = market_df[market_df['timestamp'] == timestamp]
                if not market_at_time.empty:
                    # Build regions array with price and demand for each region
                    regions = []
                    for _, row in market_at_time.iterrows():
                        regions.append({
                            "region": row['network_region'],
                            "price_$_MWh": row['price_value_$_MWh'],
                            "demand_MW": row['demand_value_MW']
                        })
                    
                    market_msg = {
                        "network_code": market_at_time.iloc[0]['network_code'],
                        "timestamp": timestamp,
                        "regions": regions
                    }
                    
                    # Publish to MQTT
                    client.publish(f"{MQTT_TOPIC}/market", json.dumps(market_msg))
                    message_count += 1
                    time.sleep(PUBLISH_DELAY_S)
                
                # Publish all facilities for this timestamp
                facilities_at_time = facility_df[facility_df['timestamp'] == timestamp]
                
                # Group by facility_code and publish each facility
                for facility_code, group in facilities_at_time.groupby('facility_code', sort=False):
                    first_row = group.iloc[0]
                    
                    current_ts = pd.to_datetime(timestamp)
                    time_window = pd.Timedelta(minutes=5)
                    
                    # Build units array
                    units = []
                    for _, row in group.iterrows():
                        # Check if unit was recently created or updated within last 5 minutes
                        created_at = pd.to_datetime(row.get('unit_created_at'), errors='coerce')
                        updated_at = pd.to_datetime(row.get('unit_updated_at'), errors='coerce')
                        
                        is_new_or_updated = False
                        if pd.notna(created_at) and (current_ts - created_at).total_seconds() <= 300 and (current_ts - created_at).total_seconds() >= 0:  # 5 min = 300s
                            is_new_or_updated = True
                        elif pd.notna(updated_at) and (current_ts - updated_at).total_seconds() <= 300 and (current_ts - updated_at).total_seconds() >= 0:
                            is_new_or_updated = True
                        
                        # Build unit data - include metadata only if new/updated
                        unit = {
                            "unit_code": row['unit_code'],
                            "power_MW": row['power_value_MW'],
                            "emissions_t": row['emission_value_t']
                        }
                        
                        if is_new_or_updated:
                            unit["metadata"] = {
                                "fueltech_id": row.get('unit_fueltech_id'),
                                "fueltech_category_1": row.get('fueltech_category_1'),
                                "capacity_registered": row.get('unit_capacity_registered'),
                                "capacity_maximum": row.get('unit_capacity_maximum')
                            }
                        
                        units.append(unit)
                    
                    # Build and publish facility message
                    facility_msg = {
                        "facility_code": facility_code,
                        "timestamp": timestamp,
                        "units": units
                    }
                    
                    if any('metadata' in u for u in units):
                        facility_msg["metadata"] = {
                            "facility_name": first_row['facility_name'],
                            "network_region": first_row['network_region'],
                            "location": {
                                "lat": first_row['location_lat'],
                                "lon": first_row['location_lng']
                            }
                        }
                    
                    # Publish to MQTT
                    client.publish(f"{MQTT_TOPIC}/facility", json.dumps(facility_msg))
                    message_count += 1
                    time.sleep(PUBLISH_DELAY_S)
            
            print(f"[INFO] Stream complete. Published {message_count} total messages.")
            
            # Exit if not replaying
            if not replay:
                print("[INFO] Single stream completed. Exiting.")
                break
            
            # Wait before replaying
            print(f"[INFO] Waiting {REPLAY_WAIT_S} seconds before replaying...")
            time.sleep(REPLAY_WAIT_S)
    
    except KeyboardInterrupt:
        print("\n[INFO] Stream interrupted by user.")
    except Exception as e:
        print(f"[ERROR] Error during streaming: {e}")
    finally:
        client.loop_stop()
        client.disconnect()
        print("[INFO] Disconnected from MQTT broker.")

def main() -> None:
    """Main entry point for the OpenElectricity data pipeline."""
    print("[INFO] Starting OpenElectricity data pipeline...")
    # End to end execution of all 3 tasks.
    # Task 1: Data retrieval
    # task1_data_retrieval()
    # Task 2: Data cleaning and integration
    # task2_data_integration()

    print("[INFO] Skipping Task 1 and Task 2 data retrieval/integration (replaying cached data).")
    # Data retrieval + integration are time-consuming, so by default we replay the
    # bundled integrated CSVs instead. To run on live data, uncomment the two tasks
    # above and set OPENELECTRICITY_API_KEY in .env (see the README). The streaming
    # stage is self-contained and does not require the batch stage to have run first.
    final_operating_facilities_df = pd.read_csv(FINAL_OPERATING_FACILITIES_OUTPUT_CSV)
    store_merged_operating_facility_data(create_db_engine(), final_operating_facilities_df)
    
    # Task 3: Stream data to MQTT broker
    prepare_stream_data()
    print("[INFO] Starting MQTT data streaming...")
    publish_data_stream(replay=True)
    
if __name__ == "__main__":
    main()
