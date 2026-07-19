"""
acquisition.py
==============
This module contains functions to fetch raw datasets from various sources, including:
- NGER datasets
- Renewable power stations data
- ABS Data by Regions

Functions:
----------
- fetch_nger(): Fetch NGER datasets for the last 10 years and save them as CSV files.
- fetch_nger_api_id(): Fetch NGER dataset IDs and metadata from the CER API and save them as a JSON file.
- fetch_renewables(): Fetch renewable power stations data (committed, approved, probable) and save them as CSV files.
- fetch_abs(dataset): Fetch ABS Data by Regions for a specified dataset and save it as an Excel file.
- fetch_all(): Wrapper function to fetch all datasets and save them to the appropriate directories.
"""

import requests
from bs4 import BeautifulSoup
import os
import requests
import json
from datetime import datetime
from urllib.parse import urljoin


def fetch_nger():
    """
    Fetch NGER datasets (recent 10 years) using IDs from 
    `nger_api_id.json` and save each as a CSV file under 
    `data/raw/nger`.

    Arguments: None 
    Returns: None
    """

    # Define the output folder and file path
    nger_data_folder = "data/batch/raw/nger"
    api_id_file = "data/batch/raw/nger/nger_api_id.json"

    # If the JSON file doesn't exist, fetch and create it
    if not os.path.exists(api_id_file):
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

            print(f"[NGER] Saved dataset {dataset_id} for year {end_year}.")
        except requests.exceptions.RequestException as e:
            print(f"An error occurred while fetching dataset {dataset_id}: {e}")
        except Exception as e:
            print(f"An unexpected error occurred for dataset {dataset_id}: {e}")


def fetch_nger_api_id():
    """
    Fetch data from the NGER API and save the extracted schemes with year ranges into a JSON file.
    Official docs: https://data.cer.gov.au/apis
    
    Arguments: None 
    Returns: None
    """
    output_file = "data/batch/raw/nger/nger_api_id.json"

    # Base URL
    base_url = "https://api.cer.gov.au/datahub-public/v1/api/Schemes"

    # Get all nger schemes
    response = requests.get(f"{base_url}")
    response.raise_for_status()
    schemes = response.json()

    filter_name = "Greenhouse and energy information by designated generation facility"

    nger_dataset_id = []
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

    print(f"Extracted NGER Schemes with Year Ranges and saved to {output_file}")

def fetch_renewables_urls_webscrape(url: str, substring: str) -> list[str]:
    """
    Scrapes a web page and returns a list of all absolute URLs whose href
    contains the specified substring and ends with 'accredited', 'committed', or 'probable'.

    Parameters:
        url (str): The URL of the web page to scrape.
        substring (str): The substring to search for within the href.

    Returns:
        list[str]: A list of absolute URLs for all matching links found.
    """
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()

        soup = BeautifulSoup(response.content, 'html.parser')
        
        # Define the allowed endings
        endings = ['accredited', 'committed', 'probable']

        # Find all <a> tags whose href contains the substring and ends with one of the specified endings
        matching_links = soup.find_all('a', href=lambda href: href and substring in href and any(href.endswith(e) for e in endings))
        
        absolute_urls = [urljoin(url, link.get('href')) for link in matching_links]
        return absolute_urls

    except requests.exceptions.RequestException as e:
        print(f"An error occurred while fetching the URL: {e}")
        return []
    
def fetch_renewables():
    """
    Fetch renewable power stations data and save them as CSV files.
    This function downloads the committed, approved, and probable power stations data
    directly from the CER website and saves them as CSV files in the `data/raw/renewables` directory.
    
    Arguments: None 
    Returns: None
    """

    # Direct CSV downloads for committed, approved, and probable power stations
    renewables_data_folder= "data/batch/raw/renewables"

    # Fetch all relevant document links
    absolute_urls = fetch_renewables_urls_webscrape(
        url="https://cer.gov.au/markets/reports-and-data/large-scale-renewable-energy-data",
        substring="/document/"
    )

    if not absolute_urls:
        print("[Renewables] Error: Could not find any download URLs. The website structure may have changed or requires JavaScript.")
        return

    # Define a mapping from URL keyword to filename
    file_mapping = {
        "accredited": "approved_power_stations.csv",
        "committed": "committed_power_stations.csv",
        "probable": "probable_power_stations.csv"
    }

    # Loop through the scraped URLs and download each one
    for url in absolute_urls:
        filename = None
        # Determine the correct filename based on the URL content
        for keyword, name in file_mapping.items():
            if keyword in url:
                filename = name
                break
        
        if not filename:
            print(f"[Renewables] Warning: Skipping unknown URL: {url}")
            continue

        try:
            # Download the file from the absolute URL
            resp = requests.get(url)
            resp.raise_for_status()
            
            # Save the file
            output_path = os.path.join(renewables_data_folder, filename)
            with open(output_path, "wb") as f:
                f.write(resp.content)
            print(f"[Renewables] Saved {filename}.")

        except requests.exceptions.RequestException as e:
            print(f"[Renewables] Error downloading {url}: {e}")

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
            print("[ABS] Saved abs_data.xlsx")
            return True

    # None found
    print("[ABS] Dataset not found, please check the name.")
    return False

def fetch_all():
    """
    Wrapper function to fetch all datasets.

    Arguments: None 
    Returns: None
    """
    # Ensure raw directories exist
    os.makedirs("data/batch/raw/abs", exist_ok=True)
    os.makedirs("data/batch/raw/nger", exist_ok=True)
    os.makedirs("data/batch/raw/renewables", exist_ok=True)

    print("Fetching all datasets...")
    fetch_nger()
    fetch_renewables()
    fetch_abs()
    print("All datasets fetched.")