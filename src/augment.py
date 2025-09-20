"""
augment.py
===========
Handles "Data Augmentation" via geocoding.

Original Assignment Statement:
--------------------------------
"Augment your integrated dataset about large-scale power stations with their geo-location 
by programmatically querying the geographic coordinates using a public geocoding API 
(such as Google Maps or OpenStreetMap/Nominatim). Document methods and API usage."
[COMP5339_2025s2_Assignment1.pdf]

Functions here:
---------------
- geocode_facilities(): look up coordinates for facility names/addresses and return updated dataset.
"""

import requests
import os
import time
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def geocode_facilities(data):
    """
    Add latitude/longitude using Nominatim API.
    """
    user_agent = os.getenv("NOMINATIM_USER_AGENT", "comp5339")
    headers = {"User-Agent": user_agent}
    base_url = "https://nominatim.openstreetmap.org/search"

    for idx, row in data.iterrows():
        query = row.get("address") or row.get("name")
        if not query:
            continue

        params = {"q": query, "format": "json", "limit": 1}
        response = requests.get(base_url, headers=headers, params=params)

        if response.status_code == 200:
            result = response.json()
            if result:
                data.at[idx, "lat"] = result[0]["lat"]
                data.at[idx, "lon"] = result[0]["lon"]

        time.sleep(1)  # Nominatim: max 1 request/sec

    return data