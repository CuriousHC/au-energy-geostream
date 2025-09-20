"""
acquisition.py
================
Handles **Data Acquisition** only.

Original Assignment Statement:
--------------------------------
"Retrieve the following datasets:
• electricity sector emissions and generation data (2014–2024) from NGER
• proposed/planned renewable power stations from CER
• ABS Data by Regions ('population and people' OR 'economy and industry')"
[COMP5339_2025s2_Assignment1.pdf]

Functions:
----------
- fetch_nger(): download NGER emissions & generation dataset
- fetch_renewables(): download CER renewable registry
- fetch_abs(): download ABS Data by Regions (one chosen dataset)
- fetch_all(): wrapper to return all raw dataframes
"""

import requests
from bs4 import BeautifulSoup
import pandas as pd
import os
import requests
import json
from datetime import datetime


def fetch_nger():
    """
    Fetch datasets using IDs from `nger_api_id.json` and save each as a CSV file.
    """

    # Define the output folder and file path
    nger_data_folder = os.path.join(os.path.dirname(__file__), '../data/raw/nger')
    os.makedirs(nger_data_folder, exist_ok=True)
    api_id_file = os.path.join(nger_data_folder, 'nger_api_id.json')

    # Check if the JSON file exists
    if not os.path.exists(api_id_file):
        print("API ID file not found. Running `fetch_nger_api_id`...")
        fetch_nger_api_id()

    # Load the JSON file
    with open(api_id_file, 'r') as f:
        nger_api_data = json.load(f)

    # Base URL for downloading datasets
    base_url = "https://api.cer.gov.au/datahub-public/v1/api/Dataset/NGER/dataset"

    # Iterate over each dataset ID and fetch the corresponding file
    for item in nger_api_data:
        dataset_id = item["id"]
        end_year = item["end_year"]

        # Construct the URL for the dataset
        dataset_url = f"{base_url}/{dataset_id}.csv"

        # Define the output file path
        output_file = os.path.join(nger_data_folder, f"nger_emissions_generation_{end_year}_{dataset_id}.csv")

        try:
            # Make the GET request to fetch the CSV file
            response = requests.get(dataset_url)
            response.raise_for_status()  # Raise an error for bad status codes

            # Save the CSV file to the raw data folder
            with open(output_file, 'wb') as f:
                f.write(response.content)

            print(f"Saved dataset {dataset_id} for year {end_year}.")
        except requests.exceptions.RequestException as e:
            print(f"An error occurred while fetching dataset {dataset_id}: {e}")
        except Exception as e:
            print(f"An unexpected error occurred for dataset {dataset_id}: {e}")


def fetch_nger_api_id():
    """
    Fetch data from the NGER API and save the extracted schemes with year ranges into a JSON file.
    Official docs: https://data.cer.gov.au/apis
    """

    # Define the output folder and file path
    raw_data_folder = os.path.join(os.path.dirname(__file__), '../data/raw/nger')
    os.makedirs(raw_data_folder, exist_ok=True)
    output_file = os.path.join(raw_data_folder, 'nger_api_id.json')

    # Base URL
    base_url = "https://api.cer.gov.au/datahub-public/v1/api/Schemes"

    # 1. Get all schemes
    response = requests.get(f"{base_url}")
    response.raise_for_status()
    schemes = response.json()

    # Debug: Print the fetched schemes
    print("Fetched Schemes:")
    print(json.dumps(schemes, indent=4))

    filter_name = "Greenhouse and energy information by designated generation facility"

    nger_scheme_id = []
    for scheme in schemes:
        # Check if the scheme has a datasetCatalog
        dataset_catalog = scheme.get("datasetCatalog", {})
        dataset_items = dataset_catalog.get("datasetCatalogItems", [])

        for dataset in dataset_items:

            if filter_name.lower() in dataset.get("displayName", "").lower():
                # Extract the year range from the displayName
                display_name = dataset.get("displayName")
                year_range = display_name.split()[-1]  # Extract the last part (e.g., "2016-17")

                # Normalize the year range by replacing non-standard dashes with a hyphen
                year_range = year_range.replace("\u2013", "-").replace("\u2014", "-")

                try:
                    # Validate and parse the year range
                    if "-" in year_range:
                        start_year, end_year = year_range.split('-')
                        start_year = int(start_year)
                        end_year = int(end_year) if len(end_year) == 4 else int("20" + end_year)
                    else:
                        raise ValueError(f"Unexpected year range format: {year_range}")

                    # Append the dataset ID and year range as a dictionary
                    nger_dataset_id.append({
                        "id": dataset["id"],
                        "displayName": dataset["displayName"],
                        "description": dataset.get("description", ""),
                        "restricted": dataset.get("restricted", False),
                        "start_year": start_year,
                        "end_year": end_year,
                    })
                except ValueError as e:
                    # Handle invalid or unexpected year formats
                    print(f"Error parsing year range '{year_range}' in dataset '{display_name}': {e}")

    # Filter to keep only the most recent 10 years
    current_year = datetime.now().year
    nger_dataset_id = [item for item in nger_dataset_id if item["end_year"] >= current_year - 10]
    # Sort the data by `id`
    nger_dataset_id = sorted(nger_dataset_id, key=lambda x: (x["id"]), reverse=True)
    # Save the extracted data to a JSON file
    with open(output_file, 'w') as f:
        json.dump(nger_dataset_id, f, indent=4)

    print(f"Extracted NGER Schemes with Year Ranges saved to {output_file}")


def fetch_renewables():
    """
    Fetch renewable power stations data using Selenium for dynamically loaded content.
    """

    renewables_data_folder = os.path.join(os.path.dirname(__file__), '../data/raw/renewables')
    os.makedirs(renewables_data_folder, exist_ok=True)

    # Direct CSV downloads for committed, approved, and probable power stations
    base_url = "https://cer.gov.au" # found through inspection of the webpage
    files = {
        "committed_power_stations.csv": "/document/power-stations-and-projects-committed",
        "approved_power_stations.csv": "/document/power-stations-and-projects-accredited",
        "probable_power_stations.csv": "/document/power-stations-and-projects-probable"
    }
  
    for filename, path in files.items():
        url = base_url + path
        resp = requests.get(url)
        resp.raise_for_status()
        with open(os.path.join(renewables_data_folder, filename), "wb") as f:
            f.write(resp.content)
        print(f"Saved {filename}")

def fetch_abs(dataset="population and people"):
    """
    Downloads an ABS Data by Regions Excel dataset to the local data directory.

    This function scrapes the ABS Data by Regions methodology webpage to find the download link for the specified dataset
    (e.g., "population and people" or "economy and industry") by searching for the dataset name in the aria-label attribute
    of anchor tags. It then downloads the corresponding .xlsx file and saves it to '../data/raw/abs/abs_data.xlsx'.

    Parameters
    ----------
    dataset : str, optional
        The dataset name to search for in the aria-label attribute (default is "population and people").

    Returns
    -------
    bool
        True if the file was downloaded and saved successfully, False if the dataset was not found.
    """
    webpage_source = requests.get("https://www.abs.gov.au/methodologies/data-region-methodology/2011-24#data-downloads").text
    content = BeautifulSoup(webpage_source, 'html5lib')

    # Get the URL for the chosen dataset
    for link in content.find_all('a', href=True):
        aria_label = link.get('aria-label', '')
        if (dataset.lower() in aria_label.lower()) and (link['href'].endswith('.xlsx')):
            data_url = link['href']
            if data_url.startswith('/'):
                data_url = "https://www.abs.gov.au" + data_url
            download_response = requests.get(data_url)
            
            # Download the file to disk in ../data/raw/abs/
            data_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'raw', 'abs')
            os.makedirs(data_dir, exist_ok=True)
            local_filename = os.path.join(data_dir, "abs_data.xlsx")
            with open(local_filename, "wb") as f:
                f.write(download_response.content)
            print("Downloaded ABS dataset and saved to:", local_filename)
            return True

    # None found
    print("Dataset not found, please check the name.")
    return False

def fetch_all():
    return {
        "nger": fetch_nger(),
        "renewables": fetch_renewables(),
        "abs": fetch_abs()
    }

if __name__ == "__main__":
    # fetch_nger()
    fetch_renewables()
    # fetch_abs()
