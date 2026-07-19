import matplotlib.pyplot as plt
import seaborn as sns
from db import execute_query, create_db_engine
import pandas as pd
import geopandas as gpd
import contextily as ctx
import os

def electricity_generation_per_state_trend(years=range(2014, 2025)):
    """
    The trend plot of electricity generation per capita per state over the years.
    """
    print("Generating electricity generation per capita per state trend plot...")
    # Query the database
    query = """
        SELECT 
            nger.year, 
            f.state, 
            SUM(nger.generation_mwh) AS total_generation_mwh, 
            a.estimated_resident_population_count, 
            (SUM(nger.generation_mwh) / NULLIF(a.estimated_resident_population_count, 0)) AS generation_per_capita
        FROM nger_emissions_generation AS nger
        LEFT JOIN facilities AS f ON nger.facility_id = f.facility_id
        LEFT JOIN abs_population AS a ON f.state = a.state AND nger.year = a.year
        GROUP BY nger.year, f.state, a.estimated_resident_population_count
        ORDER BY nger.year, f.state;
    """
    results = execute_query(query)
    nger_df = pd.DataFrame(results)
    
    # Plotting
    plt.figure(figsize=(9, 6))
    sns.lineplot(data=nger_df[nger_df['year'].isin(years)], x='year', y='generation_per_capita', hue='state', marker='o')
    plt.title('Electricity Generation per Capita per State', fontweight='bold')
    plt.xlabel('Year')
    plt.ylabel('Electricity Generation per Capita (MWh)')
    legend = plt.legend(title='State', loc='center left', bbox_to_anchor=(1, 0.5), title_fontproperties={"weight": "bold"})
    plt.grid(False)
    plt.tight_layout()

    # Save the plot to data/visualisations with high resolution
    os.makedirs("data/batch/visualisations", exist_ok=True)
    plt.savefig("data/batch/visualisations/electricity_generation_per_capita_per_state_trend.png", bbox_inches='tight', dpi=300)
    print("Plot saved to data/visualisations/electricity_generation_per_capita_per_state_trend.png")
def emission_generation_per_state_trend(years=range(2014, 2025)):
    """
    The trend plot of emission generation per capita per state over the years.
    """
    print("Generating emission generation per capita per state trend plot...")
    # Query the database
    query = """
        SELECT 
            nger.year, 
            f.state, 
            SUM(nger.emissions_total_t_co2e) AS total_emissions_t_co2e, 
            a.estimated_resident_population_count, 
            (SUM(nger.emissions_total_t_co2e) / NULLIF(a.estimated_resident_population_count, 0)) AS emissions_per_capita
        FROM nger_emissions_generation AS nger
        LEFT JOIN facilities AS f ON nger.facility_id = f.facility_id
        LEFT JOIN abs_population AS a ON f.state = a.state AND nger.year = a.year
        GROUP BY nger.year, f.state, a.estimated_resident_population_count
        ORDER BY nger.year, f.state;
    """
    results = execute_query(query)
    nger_df = pd.DataFrame(results)
    
    # Plotting
    plt.figure(figsize=(9, 6))
    sns.lineplot(data=nger_df[nger_df['year'].isin(years)], x='year', y='emissions_per_capita', hue='state', marker='o')
    plt.title('Total Emissions CO2 per Capita per State', fontweight='bold')
    plt.xlabel('Year')
    plt.ylabel('Total Emissions CO2 per Capita (t CO2e)')
    legend = plt.legend(title='State', loc='center left', bbox_to_anchor=(1, 0.5), title_fontproperties={"weight": "bold"})
    plt.grid(False)
    plt.tight_layout()

    # Save the plot to data/visualisations with high resolution
    os.makedirs("data/batch/visualisations", exist_ok=True)
    plt.savefig("data/batch/visualisations/emissions_per_capita_per_state_trend.png", bbox_inches='tight', dpi=300)
    print("Plot saved to data/visualisations/emissions_per_capita_per_state_trend.png")

def geospatial_distribution_fuel_type():
    """
    Geospatial map plot of facilities based on fuel types.
    """
    print("Generating geospatial distribution of fuel types plot...")
    # Query the database
    engine = create_db_engine()
    gdf = gpd.read_postgis(
        """
        SELECT facility_id, facility, fuel_source, geometry
        FROM facilities
        WHERE geometry IS NOT NULL;
        """,
        con=engine,
        geom_col="geometry"
    )
    engine.dispose()

    # Group less common fuel types into "Other"
    fuel_counts = gdf["fuel_source"].value_counts()
    top_fuels = fuel_counts.nlargest(6).index
    gdf["fuel_grouped"] = gdf["fuel_source"].where(
                            gdf["fuel_source"].isin(top_fuels), "Other"
                        )

    # Plot facilities with colors by fuel source
    gdf_web = gdf.to_crs(epsg=3857)
    gdf_web = gdf_web.sample(frac=1, random_state=42)  # Shuffle for better visualization

    fig, ax = plt.subplots(figsize=(10, 6))
    gdf_web.plot(ax=ax, column="fuel_grouped", legend=True, markersize=15, alpha=0.7, cmap="Dark2",
                 legend_kwds={
                                "fontsize": 8,
                                "markerscale": 0.7
                            })
    
    # Add a basemap using OpenStreetMap
    ctx.add_basemap(ax, source=ctx.providers.OpenStreetMap.Mapnik)
    ax.set_axis_off()
    ax.set_title("Facilities by Fuel Source", fontweight='bold')

    # Save the plot to data/visualisations with high resolution
    os.makedirs("data/batch/visualisations", exist_ok=True)
    plt.savefig("data/batch/visualisations/facilities_by_fuel_source.png", bbox_inches='tight', dpi=300)
    print("Plot saved to data/visualisations/facilities_by_fuel_source.png")




