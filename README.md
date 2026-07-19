<div align="center">

# ⚡ AU Energy GeoStream

**A geospatial data platform for Australia's electricity system — a decade of emissions history and a live view of the National Electricity Market, on one map.**

![Python](https://img.shields.io/badge/Python-3.10--3.12-3776AB?logo=python&logoColor=white) ![uv](https://img.shields.io/badge/env-uv-DE5FE9?logo=uv&logoColor=white) ![PostGIS](https://img.shields.io/badge/PostgreSQL-PostGIS-336791?logo=postgresql&logoColor=white) ![MQTT](https://img.shields.io/badge/streaming-MQTT-660066?logo=mqtt&logoColor=white) ![Dash](https://img.shields.io/badge/dashboard-Dash%20%2B%20Plotly-3F4F75?logo=plotly&logoColor=white)

</div>

---

Australia's power grid is mid-transition: coal is retiring, renewables are scaling, and prices now swing from record highs to _negative_ within the same day. **AU Energy GeoStream** brings that story together — it fuses **10 years of facility-level emissions & generation data** with a **live 5-minute feed of the National Electricity Market (NEM)**, geocodes every generator, and serves it all through an interactive map-based dashboard.

It helps **energy & climate analysts** track long-run emissions and generation-intensity trends, and **market & grid watchers** follow live NEM price and demand (including the negative-price events now routine as midday solar surges).

![Interactive facility map](assets/dashboard-map.png)

It runs as two connected stages over one PostGIS database:

- 🏗️ **Stage 1 — Batch ETL** builds the historical, geospatial foundation.
- 📡 **Stage 2 — Real-time streaming** layers a live operational feed on top and visualises it.

![Data engineering pipeline: batch ETL + real-time streaming](assets/data-pipeline.png)

---

## 📥 Data sources & why they matter

The platform's value is in _fusing_ sources that are normally siloed — historical regulator data, a live market feed, demographics, and geospatial coordinates.

| Source                                                                                                                         | What we collect                                                                                                                              | Why it matters                                                                                                   |
| ------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| 🏭 **NGER** — [Clean Energy Regulator API](https://data.cer.gov.au/apis)                                                       | Facility-level generation, Scope 1/2 emissions, emission intensity & grid, for **10 financial years (2015–2024)** across 400–750+ facilities | The authoritative record of _who emits what_. Enables long-run decarbonisation and intensity trends.             |
| 🌱 **Large-scale renewables** — [CER](https://cer.gov.au/markets/reports-and-data/large-scale-renewable-energy-data) (scraped) | Approved / committed / probable renewable projects with capacity & accreditation dates                                                       | Tracks the **investment pipeline** — where the grid is heading, not just where it is.                            |
| 👥 **[ABS — Population & People](https://www.abs.gov.au/methodologies/data-region-methodology/2011-24)**                       | State/territory demographics (population, density, age structure)                                                                            | Turns raw MWh and tonnes into **per-capita** metrics, making states comparable and exposing demand-side drivers. |
| ⚡ **[OpenElectricity](https://openelectricity.org.au)** — live NEM API                                                        | Real-time **power, emissions, price & demand** at 5-min intervals for **417 facilities / 543 units** across the 5 NEM regions                | The live operational layer — see generation, emissions and market prices move in near real time.                 |
| 📍 **[Google Maps](https://developers.google.com/maps/documentation/geocoding)** — Geocoding + Places                          | Coordinates for every unique facility, fuzzy-matched with a confidence score (84.7% above threshold)                                         | Makes the whole dataset **geospatial** — every generator becomes a point on the map.                             |

## 🛠️ Tech stack

| Area              | Tools                                                                                                                      |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------- |
| 🐍 Language / env | Python 3.10–3.12, [`uv`](https://docs.astral.sh/uv/)                                                                       |
| 🗄️ Storage        | PostgreSQL + **PostGIS** (spatial star schema)                                                                             |
| 🏗️ Batch ETL      | pandas, BeautifulSoup (scraping), Google Maps Geocoding + Places, rapidfuzz, GeoPandas / Shapely, SQLAlchemy + GeoAlchemy2 |
| 📡 Streaming      | OpenElectricity REST API, **paho-mqtt** (HiveMQ broker)                                                                    |
| 📊 Dashboard      | **Dash** + dash-bootstrap-components + **dash-leaflet** (map) + Plotly                                                     |
| 📉 Analysis       | matplotlib, seaborn, contextily                                                                                            |

---

## 👀 What it looks like

**Click any generator for a live detail panel** — aggregate output, a per-unit breakdown, and stacked-area history for both generation and emissions (here: Mt Piper, a 1,400 MW black-coal station).

![Facility detail panel](assets/dashboard-facility-detail.png)

**Live market trends** — price and demand per NEM region, updating as the stream arrives.

![Market price and demand](assets/dashboard-market-trends.png)

> [!NOTE]
> Negative prices are real: generators sometimes pay to offload power when supply outstrips demand — increasingly common as midday solar surges.

---

## 🚀 Quick start

> [!IMPORTANT]
> **Prerequisites:** [`uv`](https://docs.astral.sh/uv/getting-started/installation/) (`brew install uv`) and PostgreSQL + PostGIS running on port `5433`.

```bash
# 1️⃣  Database
psql -U postgres -p 5433 -c "CREATE DATABASE energy_db;"
psql -U postgres -p 5433 -d energy_db -c "CREATE EXTENSION postgis;"

# 2️⃣  Install + configure
uv sync                     # create .venv and install dependencies
cp .env.example .env        # edit DB credentials (API keys optional for cached data)

# 3️⃣  Stream + dashboard (two terminals)
uv run python src/streaming/publisher.py     # streams NEM data over MQTT
uv run python src/streaming/subscriber.py    # ingests to Postgres + serves the dashboard
```

Open **http://localhost:8050** 🎉

> [!TIP]
> **Runs on cached data out of the box** — no API keys needed. The dashboard replays bundled NEM CSVs, so you don't need to run the batch stage first. To pull live data instead, set `OPENELECTRICITY_API_KEY` in `.env` and re-enable Tasks 1–2 in `publisher.py:main()`. Let the publisher finish one full replay loop before capturing screenshots so the market charts are fully populated.

<details>
<summary>🏗️ <b>Optional — rebuild the historical database (Stage 1)</b></summary>

<br>

The batch ETL populates the emissions / renewables / population tables and writes the analysis plots. It re-scrapes CER/ABS from the web (a few minutes); it uses a committed geocoding cache (`src/batch/facilities.txt`) so no Google API key is needed.

```bash
uv run python src/batch/main.py     # ETL → PostGIS; plots → data/batch/visualisations/
```

</details>

<details>
<summary>📝 <b>USYD Assignment notes</b></summary>

<br>

This project combines two University of Sydney **COMP5339 Data Engineering** assignments into one platform: **Assignment 1** became Stage 1 (batch ETL → PostGIS) and **Assignment 2** became Stage 2 (MQTT streaming + dashboard).

**On code style:** the assignment brief required keeping the number of files to a minimum, so this isn't how the code would be structured for production — the streaming stage in particular is a couple of large scripts rather than fully separated modules. Shared configuration has been factored into `src/common/config.py`, but the publisher and subscriber otherwise keep the single-file layout the brief called for.

</details>
