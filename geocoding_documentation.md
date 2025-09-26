# Geocoding & Data Augmentation Module Documentation (`augment.py`)

## Overview

This module provides functions for geocoding Australian energy facilities, transforming latitude/longitude data into spatial objects, and supporting table union operations. It is designed to enrich facility data with geographic coordinates and confidence scores using the Google Maps API, and to prepare data for spatial analysis with GeoPandas.

---

## API Dependency

- **Google Maps Geocoding API** and **Google Places API** are used for address lookup and facility name matching.
- **API Key Storage:**  
  The API key must be stored securely in a `.env` file as `GOOGLE_MAPS_API_KEY`.  

---

## Functions

### 1. `geocode_facilities(table)`
- **Purpose:**  
  Geocode facility names/addresses to obtain latitude, longitude, and a confidence score.
- **Inputs:**  
  - `table`: Pandas DataFrame with facility info (name, state, postcode, etc.)
- **Outputs:**  
  - DataFrame with added columns: `lat`, `lon`, `confidence_score`.
- **How it works:**  
  - Constructs an address query for each facility.
  - Calls the Google Maps Geocoding API to get coordinates.
  - Calls the Google Places API to get the official place name.
  - Calls fuzzy string matching function to output the confidence score between query and results.
  - Logs geocoding attempts and results to a JSON file for traceability and ensuring no repeated API calls are needed.
- **API Calls:**  
  - Uses `requests.get()` to call both Geocoding and Places APIs.
  - Handles API errors and logs them.
- **Security:**  
  - Reads the API key from the `.env` file using `os.getenv("GOOGLE_MAPS_API_KEY")`.

---

### 2. `get_place_details(place_id)`
- **Purpose:**  
  Fetch detailed place information (name, address, coordinates) from the Google Places API using a place ID.
- **Inputs:**  
  - `place_id`: Google Place ID string.
- **Outputs:**  
  - Dictionary with place details (name, address, lat, lng, types).
- **API Call:**  
  - Uses `requests.get()` with the API key from `.env`.

---

### 3. `fuzzy_match_outputs(facility_name, result_name, result_state_match, result_postcode_match)`
- **Purpose:**  
  Compute a confidence score for the geocoding result by fuzzy-matching facility names and considering state/postcode matches.
- **Inputs:**  
  - `facility_name`: Name from your dataset.
  - `result_name`: Name from Google Places API.
  - `result_state_match`: Boolean or None.
  - `result_postcode_match`: Boolean or None.
- **Outputs:**  
  - Integer confidence score (0–100+).
- **Logic:**  
  - Returns 0 if state or postcode explicitly do not match.
  - Increases score if state/postcode match.
  - Returns fuzzy match score if no additional info.

---

### 4. `get_postal_code(result)`
- **Purpose:**  
  Extract the postal code from a Google Maps API result.
- **Inputs:**  
  - `result`: JSON object from API.
- **Outputs:**  
  - Postal code string or None.

---

### 5. `get_state(result)`
- **Purpose:**  
  Extract the state (short name, e.g., 'QLD') from a Google Maps API result.
- **Inputs:**  
  - `result`: JSON object from API.
- **Outputs:**  
  - State short name or None.

---

### 6. `geographical_points(table)`
- **Purpose:**  
  Convert latitude/longitude columns into a GeoPandas GeoDataFrame with Point geometries.
- **Inputs:**  
  - `table`: DataFrame with `lat` and `lon` columns.
- **Outputs:**  
  - GeoDataFrame with a `geometry` column.
- **Special Handling:**  
  - Replaces invalid geometries (e.g., `POINT (nan nan)`) with `None`.

---

### 7. `union_tables(tables, key_columns, unique)`
- **Purpose:**  
  Union multiple DataFrames, standardize column names, and ensure uniqueness with most recent data used.
- **Inputs:**  
  - `tables`: List of DataFrames.
  - `key_columns`: Dict mapping final column names to possible input names.
  - `unique`: List of columns to enforce uniqueness.
- **Outputs:**  
  - Unioned DataFrame with standardized columns and unique rows.

---

## Security & Best Practices

- **API Key:**  
  - Store Google Maps API key in the `.env` file as `GOOGLE_MAPS_API_KEY`.
- **Rate Limiting:**  
  - The code includes a `time.sleep(0.1)` to avoid hitting API rate limits.

---

## Example `.env` Entry

```
GOOGLE_MAPS_API_KEY=your_google_maps_api_key_here
```

---

## Dependencies

- `requests`
- `os`
- `time`
- `pandas`
- `geopandas`
- `rapidfuzz`
- `json`
- `dotenv`