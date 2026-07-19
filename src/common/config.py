"""
Shared configuration for AU Energy GeoStream.

Single source of truth for both stages (``src/batch`` and ``src/streaming``):
database credentials, geocoding / OpenElectricity API keys, MQTT settings, and
absolute data-directory paths. All values are read from a ``.env`` file at the
repository root (see ``.env.example``), with sensible defaults so the pipelines
can still run locally without one.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# --- Paths -----------------------------------------------------------------
# config.py lives at <repo>/src/common/config.py, so the repo root is two
# levels up from the containing package.
BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
BATCH_DATA = DATA_DIR / "batch"          # Stage 1 (ETL) inputs/outputs
STREAMING_DATA = DATA_DIR / "streaming"  # Stage 2 (streaming) inputs/outputs

# Load environment variables from <repo>/.env if present.
load_dotenv(BASE_DIR / ".env")

# --- Database (shared `energy_db`, produced by the batch stage) ------------
DB_NAME = os.getenv("DB_NAME", "energy_db")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5433")


def db_url() -> str:
    """SQLAlchemy connection URL (used by the batch ETL and the publisher)."""
    return (
        f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    )


def db_config() -> dict:
    """psycopg2-style connection kwargs (used by the subscriber)."""
    return {
        "dbname": DB_NAME,
        "user": DB_USER,
        "password": DB_PASSWORD,
        "host": DB_HOST,
        "port": DB_PORT,
    }


# --- Google Maps geocoding (batch stage) -----------------------------------
ENABLE_GOOGLE_MAPS_API = os.getenv("ENABLE_GOOGLE_MAPS_API", "FALSE")
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "")

# --- OpenElectricity API (streaming stage) ---------------------------------
OPENELECTRICITY_API_KEY = os.getenv("OPENELECTRICITY_API_KEY", "")

# --- MQTT (streaming stage) ------------------------------------------------
MQTT_BROKER = os.getenv("MQTT_BROKER", "broker.hivemq.com")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "comp5339/A16-G8")
