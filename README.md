# COMP5339 Assignment 1 – Data Engineering Pipeline

This project demonstrates the end-to-end data engineering lifecycle, focusing on renewable energy and emissions data. It integrates data from multiple sources, cleans and augments it, and stores it in a relational database with spatial capabilities for further analysis.

---

The **data engineering pipeline** includes:

- **Data Acquisition**: Fetching datasets from CER, ABS, and renewable energy sources.
- **Data Cleaning & Integration**: Standardizing and merging datasets.
- **Data Augmentation**: Geocoding facilities using the Google Maps API.
- **Data Transformation**: Creating an OLAP star schema for analysis.
- **Storage**: Storing data in PostgreSQL with PostGIS for spatial queries.

---

## Environment Setup

We recommend using **conda** to manage dependencies.

### 1. Create and activate conda environment

```bash
conda create -n comp5339 python=3.11 -y
conda activate comp5339
```

### 2. Install requirements

```bash
pip install -r requirements.txt
# If you encounter issues with geopandas or shapely, use conda-forge:
conda install -c conda-forge geopandas shapely
```

### 3. Install PostGIS

PostGIS is a spatial database extension for PostgreSQL. If PostgreSQL 17 is not already installed, you can download it via Homebrew (macOS) or from the [PostgreSQL Downloads page](https://www.postgresql.org/download/).

#### 3.1 Install PostGIS On macOS (via Homebrew) for example:

```bash
brew install postgis
brew services start postgresql
```

#### 3.2 Enable PostGIS in Your Database:

```bash
psql -U postgres -p 5433
```

#### 3.3 Inside `psql`:

```bash
# Create Database
CREATE DATABASE energy_db;
# Connect Database
\c energy_db
# Enable PostGIS in Database:
CREATE EXTENSION postgis;
# Verify PostGIS Installation:
SELECT postgis_version();
```

If PostGIS is installed correctly, this will return the version number (e.g., 3.3.0) then you are ready to go.

### 5. Environment Variables

Create a `.env` file in the project root with your DB and API settings:

```dotenv
# Database config
DB_NAME=comp5339
DB_USER=postgres
DB_PASSWORD=your_password
DB_HOST=localhost
DB_PORT=5433

# API config (Optional by default using pre-geocoded data)
ENABLE_GOOGLE_MAPS_API=FALSE  # `TRUE` to enable Google Maps API geocoding
GOOGLE_MAPS_API_KEY=your_google_key
```

### 6. Running the Pipeline

Run the full pipeline from `src/main.py`:

```bash
python main.py
```
