# COMP5339 Assignment 1 – Data Engineering Pipeline

This project implements the full **data engineering lifecycle** for the COMP5339 course:

- **Data Acquisition** (CER, ABS, Renewable stations)
- **Data Cleaning + Integration**
- **Data Augmentation** (geocoding via Nominatim API)
- **Data Transformation** (OLAP star schema)
- **Storage** in PostgreSQL with PostGIS

---

## 🛠️ Environment Setup

We recommend using **conda** to manage dependencies.

### 1. Clone the repository

```bash
git clone https://github.com/your-username/comp5339-assignment1.git
cd comp5339-assignment1
```

### 2. Create and activate conda environment

```bash
conda create -n comp5339 python=3.11 -y
conda activate comp5339
```

### 3. Install requirements

```
pip install -r requirements.txt
# If you encounter issues with geopandas or shapely, use conda-forge:
conda install -c conda-forge geopandas shapely
```

### 4. Install PostgreSQL + PostGIS

```
On macOS (Homebrew)
brew install postgresql@17 postgis
brew services start postgresql@17
```

Then inside psql (Mac for example)

```bash
/Library/PostgreSQL/17/bin/psql -h localhost -p 5433 -U postgres -d postgres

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

Create a .env file in the project root with your DB and API settings:

```dotenv
# Database config
DB_NAME=comp5339
DB_USER=postgres
DB_PASSWORD=your_password
DB_HOST=localhost
DB_PORT=5432

# API config
NOMINATIM_USER_AGENT=comp5339-assignment
GOOGLE_MAPS_API_KEY=your_google_key   # optional
```

### Running the Pipeline

Run the full pipeline from src/main.py:

```bash
python main.py
```
