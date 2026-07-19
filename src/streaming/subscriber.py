"""MQTT Subscriber for OpenElectricity data with PostgreSQL integration."""

import os
import sys
import json
import time
import threading
from pathlib import Path
from typing import Optional
from datetime import datetime, timedelta
import paho.mqtt.client as mqtt
import psycopg2
import pandas as pd
import logging

# Dash imports
import dash
from dash import dcc, html, Input, Output, State, dash_table
import dash_bootstrap_components as dbc
import dash_leaflet as dl
import plotly.graph_objects as go
from dash.exceptions import PreventUpdate

# Make `src/` importable (for the shared `common` package).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import config

###########################################
# MQTT Subscriber and Database Integration
###########################################

# MQTT Configuration (from shared config; subscribe to all subtopics)
MQTT_BROKER = config.MQTT_BROKER
MQTT_PORT = config.MQTT_PORT
MQTT_TOPIC = f"{config.MQTT_TOPIC}/#"

# Database Configuration (from shared config)
DB_CONFIG = config.db_config()

# Global database connection
db_conn: Optional[psycopg2.extensions.connection] = None

def get_fuel_color(fuel_tech):
    """Get color for fuel technology."""
    if not fuel_tech:
        return FUEL_TECH_COLORS['default']
    fuel_tech_lower = str(fuel_tech).lower()
    return FUEL_TECH_COLORS.get(fuel_tech_lower, FUEL_TECH_COLORS['default'])


def create_tables():
    """Create database tables if they don't exist."""
    global db_conn
    
    cursor = db_conn.cursor()
    
    # Create index on unit_code for faster lookups
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_unit_code 
        ON facilities_operating(unit_code);
    """)
    
    # Table 2: unit_data (time-series power and emissions data)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS unit_data (
            id SERIAL PRIMARY KEY,
            facility_code VARCHAR(50) NOT NULL,
            unit_code VARCHAR(50) NOT NULL,
            timestamp TIMESTAMP NOT NULL,
            power_value_MW DECIMAL(10, 4),
            emission_value_t DECIMAL(10, 4),
            received_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(facility_code, unit_code, timestamp),
            FOREIGN KEY (facility_code, unit_code) 
                REFERENCES facilities_operating(facility_code, unit_code)
                ON DELETE CASCADE
                ON UPDATE CASCADE
        );
    """)
    
    # Create indexes for faster queries
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_unit_data_timestamp 
        ON unit_data(timestamp);
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_unit_data_facility 
        ON unit_data(facility_code, timestamp);
    """)
    
    # Table 3: market_data (network-wide price and demand)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS market_data (
            id SERIAL PRIMARY KEY,
            network_code VARCHAR(10) NOT NULL,
            network_region VARCHAR(10),
            timestamp TIMESTAMP NOT NULL,
            price_value_$_MWh DECIMAL(10, 2),
            demand_value_MW DECIMAL(10, 2),
            received_at TIMESTAMP DEFAULT NOW(),
            UNIQUE(network_code, network_region, timestamp)
        );
    """)
    
    # Create index on timestamp
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_market_data_timestamp 
        ON market_data(timestamp);
    """)
    
    db_conn.commit()
    cursor.close()
    
    print("[INFO] Database tables created/verified successfully.")


def initialize_database():
    """Initialize database connection and create tables."""
    global db_conn
    
    try:
        print(f"[INFO] Connecting to PostgreSQL database at {DB_CONFIG['host']}:{DB_CONFIG['port']}...")
        db_conn = psycopg2.connect(**DB_CONFIG)
        print("[INFO] Database connection established.")
        
        # Create tables if they don't exist
        create_tables()
        
    except psycopg2.Error as e:
        print(f"[ERROR] Database connection failed: {e}")
        print(f"[INFO] Make sure PostgreSQL is running and credentials are correct.")
        raise


def update_facility_metadata(facility_code: str, metadata: dict):
    """Update facility metadata in facilities_operating table."""
    global db_conn
    cursor = db_conn.cursor()
    
    try:
        cursor.execute("""
            INSERT INTO facilities_operating 
            (facility_code, facility_name, network_region, location_lat, location_lng)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (facility_code, unit_code) 
            DO UPDATE SET
                facility_name = EXCLUDED.facility_name,
                network_region = EXCLUDED.network_region,
                location_lat = EXCLUDED.location_lat,
                location_lng = EXCLUDED.location_lng,
                updated_at = NOW()
            WHERE facilities_operating.facility_code = EXCLUDED.facility_code
        """, (
            facility_code,
            metadata.get('facility_name'),
            metadata.get('network_region'),
            metadata.get('location', {}).get('lat'),
            metadata.get('location', {}).get('lon')
        ))
        
        db_conn.commit()
        
    except psycopg2.Error as e:
        print(f"[ERROR] Failed to update facility metadata: {e}")
        db_conn.rollback()
    finally:
        cursor.close()


def update_unit_metadata(facility_code: str, unit_code: str, metadata: dict):
    """Update unit metadata in facilities_operating table."""
    global db_conn
    cursor = db_conn.cursor()
    
    try:
        cursor.execute("""
            INSERT INTO facilities_operating 
            (facility_code, unit_code, unit_fueltech_id, fueltech_category_1, unit_capacity_registered, unit_capacity_maximum, unit_updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (facility_code, unit_code) 
            DO UPDATE SET
                unit_fueltech_id = EXCLUDED.unit_fueltech_id,
                fueltech_category_1 = EXCLUDED.fueltech_category_1,
                unit_capacity_registered = EXCLUDED.unit_capacity_registered,
                unit_capacity_maximum = EXCLUDED.unit_capacity_maximum,
                unit_updated_at = NOW()
        """, (
            facility_code,
            unit_code,
            metadata.get('fueltech_id'),
            metadata.get('fueltech_category_1'),
            metadata.get('capacity_registered'),
            metadata.get('capacity_maximum')
        ))
        
        db_conn.commit()
        
    except psycopg2.Error as e:
        print(f"[ERROR] Failed to update unit metadata: {e}")
        db_conn.rollback()
    finally:
        cursor.close()


def insert_unit_data(facility_code: str, unit_code: str, timestamp: str, power_mw: float, emissions_t: float):
    """Insert unit time-series data into unit_data table."""
    global db_conn
    cursor = db_conn.cursor()
    
    try:
        cursor.execute("""
            INSERT INTO unit_data 
            (facility_code, unit_code, timestamp, power_value_MW, emission_value_t, received_at)
            VALUES (%s, %s, %s, %s, %s, NOW())
            ON CONFLICT (facility_code, unit_code, timestamp) 
            DO UPDATE SET
                power_value_MW = EXCLUDED.power_value_MW,
                emission_value_t = EXCLUDED.emission_value_t,
                received_at = NOW()
        """, (
            facility_code,
            unit_code,
            timestamp,
            power_mw,
            emissions_t
        ))
        
        db_conn.commit()
        
    except psycopg2.Error as e:
        db_conn.rollback()
    finally:
        cursor.close()


def insert_market_data(data: dict):
    """Insert market data into market_data table."""
    global db_conn
    cursor = db_conn.cursor()
    
    try:
        network_code = data.get('network_code')
        timestamp = data.get('timestamp')
        regions = data.get('regions', [])
        
        for region_data in regions:
            cursor.execute("""
                INSERT INTO market_data 
                (network_code, network_region, timestamp, price_value_$_MWh, demand_value_MW, received_at)
                VALUES (%s, %s, %s, %s, %s, NOW())
                ON CONFLICT (network_code, network_region, timestamp) 
                DO UPDATE SET
                    price_value_$_MWh = EXCLUDED.price_value_$_MWh,
                    demand_value_MW = EXCLUDED.demand_value_MW,
                    received_at = NOW()
            """, (
                network_code,
                region_data.get('region'),
                timestamp,
                region_data.get('price_$_MWh'),
                region_data.get('demand_MW')
            ))
        
        db_conn.commit()
        
    except psycopg2.Error as e:
        db_conn.rollback()
    finally:
        cursor.close()


def on_connect(client, userdata, flags, rc):
    """Callback when connected to MQTT broker."""
    if rc == 0:
        print(f"[INFO] Connected to MQTT broker: {MQTT_BROKER}")
        client.subscribe(MQTT_TOPIC)
        print(f"[INFO] Subscribed to topic: {MQTT_TOPIC}")
    else:
        print(f"[ERROR] Failed to connect to MQTT broker, return code: {rc}")


def on_message(client, userdata, msg):
    """Callback when a message is received."""
    try:
        # Parse JSON payload
        data = json.loads(msg.payload.decode())
        
        # Handle facility data
        if "facility" in msg.topic:
            facility_code = data.get('facility_code')
            timestamp = data.get('timestamp')
            
            # Update facility metadata if provided
            if 'metadata' in data:
                update_facility_metadata(facility_code, data['metadata'])
            
            # Process each unit
            for unit in data.get('units', []):
                unit_code = unit.get('unit_code')
                
                # Update unit metadata if provided
                if 'metadata' in unit:
                    update_unit_metadata(facility_code, unit_code, unit['metadata'])
                
                # Insert unit time-series data
                insert_unit_data(
                    facility_code,
                    unit_code,
                    timestamp,
                    unit.get('power_MW'),
                    unit.get('emissions_t')
                )
        
        # Handle market data
        elif "market" in msg.topic:
            insert_market_data(data)
    
    except json.JSONDecodeError as e:
        print(f"[ERROR] Failed to parse message JSON: {e}")
    except Exception as e:
        print(f"[ERROR] Error processing message: {e}")


################
# Map Dashboard
################

def get_db_connection():
    """Get a new database connection for dashboard queries."""
    return psycopg2.connect(**DB_CONFIG)

# Fuel Technology Color Mapping 
FUEL_TECH_COLORS = {
    'solar': '#F6D55C',
    'wind': '#3CAEA3',
    'battery': '#20639B',
    'pumps': "#925BB4",
    'hydro': "#A8C7E0",
    'coal': '#1B3F5F',
    'gas': '#ED553B',
    'bioenergy': '#3CAEA3',
    'distillate': '#ED553B',
    'default': '#808080'
}

def query_facilities_list(network_filter=None, tech_filter=None, search_text=''):
    """Query facilities list for table and map with aggregated tech."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    network_filter = network_filter or []
    tech_filter = tech_filter or []
    where_conditions = [
        "f.facility_name IS NOT NULL",
        "f.location_lat IS NOT NULL",
        "f.location_lng IS NOT NULL"
    ]
    
    params = {}
    
    if network_filter and len(network_filter) > 0:
        where_conditions.append("f.network_region = ANY(%(networks)s)")
        params['networks'] = network_filter
    
    if tech_filter and len(tech_filter) > 0:
        where_conditions.append("f.fueltech_category_1 = ANY(%(techs)s)")
        params['techs'] = tech_filter
    
    if search_text:
        where_conditions.append("LOWER(f.facility_name) LIKE %(search_pattern)s")
        params['search_pattern'] = f'%{search_text.lower()}%'
    
    where_clause = " AND ".join(where_conditions)
    
    query = f"""
        WITH capacity_by_tech AS (
            SELECT 
                facility_code,
                fueltech_category_1,
                SUM(unit_capacity_registered) as tech_capacity
            FROM facilities_operating
            GROUP BY facility_code, fueltech_category_1
        ),
        dominant_tech AS (
            SELECT DISTINCT ON (facility_code)
                facility_code,
                fueltech_category_1 as dominant_fueltech
            FROM capacity_by_tech
            ORDER BY facility_code, tech_capacity DESC
        )
        SELECT 
            f.facility_code,
            f.facility_name,
            f.network_region,
            f.location_lat,
            f.location_lng,
            STRING_AGG(DISTINCT f.fueltech_category_1, ' / ' ORDER BY f.fueltech_category_1) as technology,
            MIN(f.unit_created_at) as commenced_date,
            SUM(f.unit_capacity_registered) as total_capacity_mw,
            MAX(dt.dominant_fueltech) as dominant_fueltech
        FROM facilities_operating f
        LEFT JOIN dominant_tech dt ON f.facility_code = dt.facility_code
        WHERE {where_clause}
        GROUP BY f.facility_code, f.facility_name, f.network_region, 
                 f.location_lat, f.location_lng
        ORDER BY f.facility_name
    """
    
    cursor.execute(query, params)
    
    results = cursor.fetchall()
    cursor.close()
    conn.close()
    
    return results


def query_unit_details(facility_code):
    """Query unit details for selected facility."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    query = """
        SELECT 
            unit_code,
            fueltech_category_1,
            unit_capacity_registered,
            unit_capacity_maximum,
            unit_created_at,
            unit_updated_at
        FROM facilities_operating
        WHERE facility_code = %s
        ORDER BY unit_code
    """
    
    cursor.execute(query, (facility_code,))
    results = cursor.fetchall()
    cursor.close()
    conn.close()
    
    return results


def query_facility_info(facility_code):
    """Query facility basic info."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    query = """
        SELECT 
            facility_name,
            network_region,
            STRING_AGG(DISTINCT fueltech_category_1, ' / ' ORDER BY fueltech_category_1) as technology,
            SUM(unit_capacity_registered) as total_capacity,
            location_lat,
            location_lng
        FROM facilities_operating
        WHERE facility_code = %s
        GROUP BY facility_name, network_region, location_lat, location_lng
        LIMIT 1
    """
    
    cursor.execute(query, (facility_code,))
    result = cursor.fetchone()
    cursor.close()
    conn.close()
    
    return result


def query_generation_by_unit(facility_code, hours=24):
    """Query generation history per unit for stacked chart."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    query = """
        SELECT 
            ud.timestamp,
            ud.unit_code,
            fo.fueltech_category_1,
            ud.power_value_MW
        FROM unit_data ud
        JOIN facilities_operating fo 
            ON ud.facility_code = fo.facility_code 
            AND ud.unit_code = fo.unit_code
        WHERE ud.facility_code = %s
        ORDER BY ud.timestamp DESC, ud.unit_code
        LIMIT 500
    """
    
    cursor.execute(query, (facility_code,))
    results = cursor.fetchall()
    results = list(reversed(results))
    cursor.close()
    conn.close()
    
    return results


def query_emissions_by_unit(facility_code, hours=24):
    """Query emissions history per unit for stacked chart."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    query = """
        SELECT 
            ud.timestamp,
            ud.unit_code,
            fo.fueltech_category_1,
            ud.emission_value_t
        FROM unit_data ud
        JOIN facilities_operating fo 
            ON ud.facility_code = fo.facility_code 
            AND ud.unit_code = fo.unit_code
        WHERE ud.facility_code = %s
        ORDER BY ud.timestamp DESC, ud.unit_code
        LIMIT 500
    """
    
    cursor.execute(query, (facility_code,))
    results = cursor.fetchall()
    results = list(reversed(results))
    cursor.close()
    conn.close()
    
    return results


def query_market_price(hours=24):
    """Query market price for all regions."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    query = """
        SELECT 
            network_region,
            timestamp,
            price_value_$_MWh
        FROM market_data
        WHERE network_region IS NOT NULL
        ORDER BY network_region, timestamp
    """
    
    cursor.execute(query)
    results = cursor.fetchall()
    cursor.close()
    conn.close()
    
    return results


def query_market_demand(hours=24):
    """Query market demand for all regions."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    query = """
        SELECT 
            network_region,
            timestamp,
            demand_value_MW
        FROM market_data
        WHERE network_region IS NOT NULL
        ORDER BY network_region, timestamp
    """
    
    cursor.execute(query)
    results = cursor.fetchall()
    cursor.close()
    conn.close()
    
    return results


def get_filter_options():
    """Get unique network regions and technologies for filters."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Get unique network regions
    cursor.execute("""
        SELECT DISTINCT network_region 
        FROM facilities_operating 
        WHERE network_region IS NOT NULL
        ORDER BY network_region
    """)
    networks = [row[0] for row in cursor.fetchall()]
    
    # Get unique technologies
    cursor.execute("""
        SELECT DISTINCT fueltech_category_1 
        FROM facilities_operating 
        WHERE fueltech_category_1 IS NOT NULL
        ORDER BY fueltech_category_1
    """)
    techs = [row[0] for row in cursor.fetchall()]
    
    cursor.close()
    conn.close()
    
    return networks, techs


def build_map_markers(facilities, selected_facility_code=None):
    """Build map markers from facilities list with fixed pixel sizing."""
    markers = []
    
    for fac in facilities:
        facility_code = fac[0]
        facility_name = fac[1]
        lat = float(fac[3])
        lng = float(fac[4])
        tech = fac[5]
        capacity = float(fac[7]) if fac[7] else 0.0
        dominant_tech = fac[8] if len(fac) > 8 and fac[8] else None
        
        primary_tech = dominant_tech if dominant_tech else (tech.split('/')[0].strip() if tech else 'default')
        color = get_fuel_color(primary_tech)
        
        is_selected = (selected_facility_code == facility_code)
        
        radius = 3
        
        if is_selected:
            radius = 5
            fill_opacity = 1.0
            weight = 3
        else:
            fill_opacity = 0.7
            weight = 1
        
        marker = dl.CircleMarker(
            center=[lat, lng],
            radius=radius,
            color=color,
            fillColor=color,
            fillOpacity=fill_opacity,
            weight=weight,
            bubblingMouseEvents=False,
            children=[
                dl.Tooltip(facility_name),
                dl.Popup(
                    html.Div([
                        html.H6(facility_name, style={'marginBottom': '4px', 'color': '#1e3a8a', 'fontSize': '14px'}),
                    ], style={'textAlign': 'center'}),
                    maxWidth=200
                )
            ],
            id={'type': 'facility-marker', 'index': facility_code}
        )
        markers.append(marker)
    
    return markers


# Initialize Dash app with Bootstrap theme
app = dash.Dash(
    __name__,
    external_stylesheets=[dbc.themes.BOOTSTRAP],
    suppress_callback_exceptions=True
)

# App layout
app.layout = dbc.Container([
    # Header
    dbc.Row([
        dbc.Col([
            html.Div([
                html.H2("National Electricity Market", 
                       style={'color': '#1e3a8a', 'fontWeight': 'bold', 'marginBottom': '0px'})
            ], className="text-center", style={'padding': '15px 20px 10px 20px', 'backgroundColor': '#f8fafc', 'borderRadius': '8px'})
        ])
    ], className="mb-2"),
    
    # Filters Section
    dbc.Row([
        dbc.Col([
            html.Label("Network Region:", style={'fontWeight': '600', 'color': '#334155'}),
            dcc.Dropdown(
                id='network-filter',
                options=[{'label': 'All', 'value': 'All'}],
                value=[],
                multi=True,
                placeholder='Select network regions...',
                style={'borderColor': '#cbd5e1'}
            )
        ], width=3),
        dbc.Col([
            html.Label("Technology:", style={'fontWeight': '600', 'color': '#334155'}),
            dcc.Dropdown(
                id='tech-filter',
                options=[{'label': 'All', 'value': 'All'}],
                value=[],
                multi=True,
                placeholder='Select technologies...',
                style={'borderColor': '#cbd5e1'}
            )
        ], width=3),
        dbc.Col([
            html.Label("Search Facility:", style={'fontWeight': '600', 'color': '#334155'}),
            dcc.Input(
                id='search-box',
                type='text',
                placeholder='Type facility name...',
                style={'width': '100%', 'height': '38px', 'borderRadius': '4px', 'border': '1px solid #cbd5e1', 'padding': '0 12px'}
            )
        ], width=6),
    ], className="mb-3", style={'padding': '15px', 'backgroundColor': 'white', 'borderRadius': '8px', 'boxShadow': '0 1px 3px rgba(0,0,0,0.1)'}),
    
    # Map Section
    dbc.Row([
        dbc.Col([
            html.H5("Map", style={'color': '#1e3a8a', 'fontWeight': '600', 'marginBottom': '10px'}),
            html.Div([
                dl.Map(
                    id='facility-map',
                    center=[-28, 134],
                    zoom=5,
                    zoomControl=False,
                    style={'height': '800px', 'width': '100%', 'borderRadius': '8px'},
                    children=[
                        dl.TileLayer(
                            url='https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png',
                            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'
                        ),
                        dl.LayerGroup(id='facility-markers'),
                        dl.ZoomControl(position='topright')
                    ]
                )
            ], style={'boxShadow': '0 1px 3px rgba(0,0,0,0.1)', 'borderRadius': '8px', 'overflow': 'hidden', 'position': 'relative'}, id='map-container')
        ], width=12),
    ], className="mb-4"),
    
    # Side Panel for Facility Details
    html.Div([
        html.Div([
            html.Div([
                html.H5(id='facility-panel-title', style={'margin': '0', 'color': '#1e3a8a', 'fontWeight': '600', 'fontSize': '16px'}),
                html.Button('×', id='close-panel', 
                           style={'background': 'none', 'border': 'none', 'fontSize': '28px', 
                                  'cursor': 'pointer', 'color': '#64748b', 'padding': '0', 
                                  'width': '30px', 'height': '30px', 'lineHeight': '1'})
            ], id='facility-panel-header',
               style={'display': 'flex', 'justifyContent': 'space-between', 'alignItems': 'center',
                     'padding': '15px 20px', 'borderBottom': '1px solid #e2e8f0', 'backgroundColor': 'white',
                     'cursor': 'move', 'borderTopLeftRadius': '12px', 'borderTopRightRadius': '12px'}),
            html.Div(id='facility-panel-body',
                    style={'padding': '15px', 'overflowY': 'auto', 'height': 'calc(100% - 60px)', 'backgroundColor': 'white'})
        ], id='facility-panel-card', style={
            'position': 'fixed',
            'left': '20px',
            'top': '150px',
            'width': 'calc(35% - 30px)',
            'maxWidth': '550px',
            'height': 'calc(100vh - 180px)',
            'maxHeight': '800px',
            'backgroundColor': 'white',
            'borderRadius': '12px',
            'boxShadow': '0 4px 20px rgba(0,0,0,0.2)',
            'zIndex': '1000'
        })
    ], id='facility-panel', style={'display': 'none'}),
    
    # Market Trends Section
    html.Hr(style={'borderColor': '#cbd5e1', 'margin': '30px 0'}),
    dbc.Row([
        dbc.Col([
            html.H4("Market Trends", style={'color': '#1e3a8a', 'fontWeight': '600', 'marginBottom': '20px'})
        ])
    ]),
    dbc.Row([
        # Market Price Chart
        dbc.Col([
            html.Div(
                dcc.Graph(id='market-price-chart'),
                style={'backgroundColor': 'white', 'borderRadius': '8px', 'boxShadow': '0 1px 3px rgba(0,0,0,0.1)', 'padding': '10px'}
            )
        ], width=6),
        
        # Market Demand Chart
        dbc.Col([
            html.Div(
                dcc.Graph(id='market-demand-chart'),
                style={'backgroundColor': 'white', 'borderRadius': '8px', 'boxShadow': '0 1px 3px rgba(0,0,0,0.1)', 'padding': '10px'}
            )
        ], width=6),
    ]),
    
    # Data stores
    dcc.Store(id='selected-facility-code', data=None),
    dcc.Store(id='drag-dummy', data=None),
    dcc.Interval(id='interval-component', interval=1000, n_intervals=0)

], fluid=True, style={'backgroundColor': '#f1f5f9', 'padding': '10px 20px'})


# Make the facility detail panel draggable by its header (clientside: attaches
# mouse handlers once on load and moves the panel by mutating its style directly).
app.clientside_callback(
    """
    function(_) {
        if (window._facilityPanelDragInit) { return window.dash_clientside.no_update; }
        function setup() {
            var card = document.getElementById('facility-panel-card');
            var handle = document.getElementById('facility-panel-header');
            if (!card || !handle) { setTimeout(setup, 300); return; }
            window._facilityPanelDragInit = true;
            var dragging = false, startX = 0, startY = 0, originX = 0, originY = 0;
            handle.addEventListener('mousedown', function(e) {
                if (e.target && e.target.id === 'close-panel') { return; }
                var rect = card.getBoundingClientRect();
                card.style.transform = 'none';
                card.style.right = 'auto';
                card.style.left = rect.left + 'px';
                card.style.top = rect.top + 'px';
                dragging = true;
                startX = e.clientX; startY = e.clientY;
                originX = rect.left; originY = rect.top;
                e.preventDefault();
            });
            document.addEventListener('mousemove', function(e) {
                if (!dragging) { return; }
                card.style.left = (originX + e.clientX - startX) + 'px';
                card.style.top = (originY + e.clientY - startY) + 'px';
            });
            document.addEventListener('mouseup', function() { dragging = false; });
        }
        setup();
        return window.dash_clientside.no_update;
    }
    """,
    Output('drag-dummy', 'data'),
    Input('facility-panel', 'id'),
)


# Callback to handle side panel visibility and facility selection
@app.callback(
    [Output('facility-panel', 'style'),
     Output('selected-facility-code', 'data')],
    [Input({'type': 'facility-marker', 'index': dash.dependencies.ALL}, 'n_clicks'),
     Input('close-panel', 'n_clicks')],
    [State('facility-panel', 'style')],
    prevent_initial_call=True
)
def toggle_side_panel_and_select(marker_clicks, close_clicks, current_style):
    """Toggle side panel visibility and select facility."""
    ctx = dash.callback_context
    if not ctx.triggered:
        raise PreventUpdate
    
    trigger_id = ctx.triggered[0]['prop_id'].split('.')[0]
    
    if trigger_id == 'close-panel':
        return {'display': 'none'}, None
    
    if 'facility-marker' in trigger_id:
        if marker_clicks and any(marker_clicks):
            facility_code = eval(trigger_id)['index']
            return {'display': 'block'}, facility_code
    
    raise PreventUpdate


# Callback to populate filter dropdowns
@app.callback(
    [Output('network-filter', 'options'),
     Output('tech-filter', 'options')],
    [Input('interval-component', 'n_intervals')]
)
def update_filter_options(n):
    """Update filter dropdown options from database."""
    try:
        networks, techs = get_filter_options()
        
        network_options = [{'label': net, 'value': net} for net in networks]
        
        tech_options = [{'label': tech, 'value': tech} for tech in techs]
        
        return network_options, tech_options
    except Exception as e:
        print(f"[ERROR] Failed to update filter options: {e}")
        return [], []


# Callback to update map markers based on filters
@app.callback(
    Output('facility-markers', 'children'),
    [Input('network-filter', 'value'),
     Input('tech-filter', 'value'),
     Input('search-box', 'value')],
    [State('selected-facility-code', 'data')]
)
def update_map_markers(network, tech, search, selected_facility_code):
    """Update map markers based on filters."""
    try:
        search = search or ''
        facilities = query_facilities_list(network, tech, search)
        
        if not facilities:
            return []
        
        markers = build_map_markers(facilities, selected_facility_code)
        
        return markers
        
    except Exception as e:
        print(f"[ERROR] Failed to update map markers: {e}")
        return []

# Callback to update side panel content with facility details
@app.callback(
    [Output('facility-panel-title', 'children'),
     Output('facility-panel-body', 'children')],
    [Input('selected-facility-code', 'data'),
     Input('interval-component', 'n_intervals')]
)
def update_facility_panel(facility_code, n):
    """Update side panel with selected facility details."""
    if not facility_code:
        return "Facility Details", html.Div("No facility selected")
    
    try:
        # Get facility info
        facility_info = query_facility_info(facility_code)
        if not facility_info:
            return "Facility not found", html.Div()
        
        facility_name = facility_info[0]
        network_region = facility_info[1]
        tech = facility_info[2]
        total_capacity = facility_info[3]
        
        units = query_unit_details(facility_code)
        
        gen_by_unit = query_generation_by_unit(facility_code, hours=48)
        emissions_by_unit = query_emissions_by_unit(facility_code, hours=48)
        
        latest_gen_per_unit = {}
        latest_em_per_unit = {}
        
        for row in gen_by_unit:
            unit_code = row[1]
            power_value = float(row[3]) if row[3] else None
            latest_gen_per_unit[unit_code] = power_value
        
        for row in emissions_by_unit:
            unit_code = row[1]
            emission_value = float(row[3]) if row[3] else None
            latest_em_per_unit[unit_code] = emission_value
        
        unit_table_data = []
        for unit in units:
            
            latest_gen = latest_gen_per_unit.get(unit[0])
            latest_em = latest_em_per_unit.get(unit[0])
            
            unit_table_data.append({
                'Unit': unit[0],
                'Fuel Tech': unit[1] if unit[1] else 'N/A',
                'Current Gen (MW)': f"{latest_gen:.2f}" if latest_gen is not None else '—',
                'Current Emissions (t)': f"{latest_em:.2f}" if latest_em is not None else '—',
                'Registered': f"{unit[2]:.1f}" if unit[2] else 'N/A'
            })
        
        unit_table = dash_table.DataTable(
            columns=[
                {'name': 'Unit', 'id': 'Unit'},
                {'name': 'Fuel Tech', 'id': 'Fuel Tech'},
                {'name': 'Current Gen (MW)', 'id': 'Current Gen (MW)'},
                {'name': 'Current Emissions (t)', 'id': 'Current Emissions (t)'},
                {'name': 'Registered', 'id': 'Registered'},
            ],
            data=unit_table_data,
            style_cell={
                'textAlign': 'left', 
                'padding': '10px', 
                'fontSize': '13px',
                'fontFamily': 'Arial, sans-serif',
                'color': '#334155'
            },
            style_header={
                'backgroundColor': '#475569',
                'color': 'white',
                'fontWeight': '600',
                'border': '1px solid #475569'
            },
            style_data={
                'border': '1px solid #e2e8f0'
            },
            style_data_conditional=[
                {
                    'if': {'row_index': 'odd'},
                    'backgroundColor': '#f8fafc'
                },
                {
                    'if': {'row_index': 'even'},
                    'backgroundColor': 'white'
                }
            ]
        )
        
        total_current_gen = sum([v for v in latest_gen_per_unit.values() if v is not None])
        total_current_em = sum([v for v in latest_em_per_unit.values() if v is not None])
        gen_chart = go.Figure()
        
        if gen_by_unit and len(gen_by_unit) > 0:
            units_gen = {}
            for row in gen_by_unit:
                timestamp = row[0]
                unit_code = row[1]
                fuel_tech = row[2]
                power_value = float(row[3]) if row[3] else 0
                
                if unit_code not in units_gen:
                    units_gen[unit_code] = {
                        'timestamps': [],
                        'values': [],
                        'fuel_tech': fuel_tech
                    }
                units_gen[unit_code]['timestamps'].append(timestamp)
                units_gen[unit_code]['values'].append(power_value)
            
            all_values = [float(row[3]) if row[3] else 0 for row in gen_by_unit]
            avg_gen = sum(all_values) / len(all_values) if all_values else 0
            unit_list = list(units_gen.items())
            num_units = len(unit_list)
            
            for idx, (unit_code, data) in enumerate(unit_list):
                fuel_tech = data['fuel_tech']
                base_color = get_fuel_color(fuel_tech)
                
                # Create opacity gradient: from 1.0 to 0.5 (darker at bottom, lighter on top)
                opacity = 1.0 - (0.5 * idx / max(1, num_units - 1))
                
                # Convert hex to rgba with opacity
                if base_color.startswith('#'):
                    r = int(base_color[1:3], 16)
                    g = int(base_color[3:5], 16)
                    b = int(base_color[5:7], 16)
                    fillcolor = f'rgba({r},{g},{b},{opacity})'
                else:
                    fillcolor = base_color
                
                gen_chart.add_trace(go.Scatter(
                    x=data['timestamps'],
                    y=data['values'],
                    mode='lines',
                    stackgroup='one',
                    name=unit_code,
                    line=dict(width=0),
                    fillcolor=fillcolor,
                    hovertemplate=f'<b>{unit_code}</b><br>%{{y:.2f}} MW<extra></extra>'
                ))
        else:
            avg_gen = 0
        
        gen_chart.update_layout(
            title=f"Generation MW {' ' * 40} Av. {avg_gen:.1f} MW",
            title_font=dict(size=14, color='#334155', family='Arial'),
            xaxis_title="Time",
            yaxis_title="MW",
            height=300,
            margin=dict(l=40, r=40, t=40, b=60),
            plot_bgcolor='#f8fafc',
            paper_bgcolor='white',
            xaxis=dict(
                gridcolor='#e2e8f0',
                type='date',
                tickformat='%d %b %Y\n%H:%M',
                tickangle=0
            ),
            yaxis=dict(gridcolor='#e2e8f0'),
            hovermode='x unified',
            showlegend=True,
            legend=dict(
                orientation="v",
                yanchor="top",
                y=1,
                xanchor="left",
                x=1.02,
                font=dict(size=10)
            )
        )
        
        emissions_chart = go.Figure()
        
        if emissions_by_unit and len(emissions_by_unit) > 0:
            units_em = {}
            for row in emissions_by_unit:
                timestamp = row[0]
                unit_code = row[1]
                fuel_tech = row[2]
                emission_value = float(row[3]) if row[3] else 0
                
                if unit_code not in units_em:
                    units_em[unit_code] = {
                        'timestamps': [],
                        'values': [],
                        'fuel_tech': fuel_tech
                    }
                units_em[unit_code]['timestamps'].append(timestamp)
                units_em[unit_code]['values'].append(emission_value)
            
            all_values = [float(row[3]) if row[3] else 0 for row in emissions_by_unit]
            avg_em = sum(all_values) / len(all_values) if all_values else 0
            unit_list = list(units_em.items())
            num_units = len(unit_list)
            
            for idx, (unit_code, data) in enumerate(unit_list):
                fuel_tech = data['fuel_tech']
                base_color = get_fuel_color(fuel_tech)
                
                # Create opacity gradient: from 1.0 to 0.5 (darker at bottom, lighter on top)
                opacity = 1.0 - (0.5 * idx / max(1, num_units - 1))
                
                # Convert hex to rgba with opacity
                if base_color.startswith('#'):
                    r = int(base_color[1:3], 16)
                    g = int(base_color[3:5], 16)
                    b = int(base_color[5:7], 16)
                    fillcolor = f'rgba({r},{g},{b},{opacity})'
                else:
                    fillcolor = base_color
                
                emissions_chart.add_trace(go.Scatter(
                    x=data['timestamps'],
                    y=data['values'],
                    mode='lines',
                    stackgroup='one',
                    name=unit_code,
                    line=dict(width=0),
                    fillcolor=fillcolor,
                    hovertemplate=f'<b>{unit_code}</b><br>%{{y:.2f}} t<extra></extra>'
                ))
        else:
            avg_em = 0
        
        emissions_chart.update_layout(
            title=f"Emissions (tonnes CO2) {' ' * 30} Av. {avg_em:.1f} t",
            title_font=dict(size=14, color='#334155', family='Arial'),
            xaxis_title="Time",
            yaxis_title="Tonnes CO2",
            height=300,
            margin=dict(l=40, r=40, t=40, b=60),
            plot_bgcolor='#f8fafc',
            paper_bgcolor='white',
            xaxis=dict(
                gridcolor='#e2e8f0',
                type='date',
                tickformat='%d %b %Y\n%H:%M',
                tickangle=0
            ),
            yaxis=dict(gridcolor='#e2e8f0'),
            hovermode='x unified',
            showlegend=True,
            legend=dict(
                orientation="v",
                yanchor="top",
                y=1,
                xanchor="left",
                x=1.02,
                font=dict(size=10)
            )
        )
        
        panel_content = html.Div([
            html.Div([
                html.Div([
                    html.Span("Technology: ", style={'fontWeight': '600', 'color': '#334155'}),
                    html.Span(f"{tech}", style={'fontWeight': '600','color': '#334155'}),
                ], style={'marginBottom': '5px'}),
                html.Div([
                    html.Span(f"Generator Capacity (Registered): {total_capacity:.1f} MW", style={'fontWeight': '600', 'color': '#334155'}),
                ], style={'marginBottom': '5px'}),
                html.Div([
                    html.Span(f"Current Generation: {total_current_gen:.2f} MW", style={'fontWeight': '600', 'color': '#334155'}),
                ], style={'marginBottom': '5px'}),
                html.Div([
                    html.Span(f"Current Emissions: {total_current_em:.2f} t", style={'fontWeight': '600', 'color': '#334155'}),
                ]),
            ], style={'fontSize': '15px', 'marginBottom': '15px'}),
            
            html.H6("Unit Details", style={'color': '#334155', 'fontWeight': '600', 'marginTop': '15px', 'marginBottom': '10px'}),
            unit_table,
            
            html.Div(style={'margin': '20px 0'}),
            
            html.Div(dcc.Graph(figure=gen_chart), 
                    style={'backgroundColor': 'white', 'borderRadius': '8px', 'padding': '10px', 
                           'boxShadow': '0 1px 3px rgba(0,0,0,0.1)', 'marginBottom': '15px'}),
            
            html.Div(dcc.Graph(figure=emissions_chart),
                    style={'backgroundColor': 'white', 'borderRadius': '8px', 'padding': '10px', 
                           'boxShadow': '0 1px 3px rgba(0,0,0,0.1)'}),
        ])
        
        title = f"{facility_name}"
        
        return title, panel_content
        
    except Exception as e:
        print(f"[ERROR] Failed to update facility modal: {e}")
        return f"Error loading facility: {facility_code}", html.Div()


# Callback to update market trends
@app.callback(
    [Output('market-price-chart', 'figure'),
     Output('market-demand-chart', 'figure')],
    [Input('interval-component', 'n_intervals')]
)
def update_market_trends(n):
    """Update market price and demand charts."""
    try:
        price_data = query_market_price(hours=24)
        demand_data = query_market_demand(hours=24)
        region_colors = {
            'NSW': "#688F69",
            'VIC': '#78A1BB',
            'QLD': '#FDD692',
            'SA': '#EC7357',
            'TAS': '#A1614E'
        }
        
        price_fig = go.Figure()
        regions = {}
        for row in price_data:
            region = row[0]
            if region not in regions:
                regions[region] = {'timestamps': [], 'prices': []}
            regions[region]['timestamps'].append(row[1])
            regions[region]['prices'].append(float(row[2]) if row[2] else 0)
        
        for region, data in regions.items():
            color = region_colors.get(region, '#64748b')
            price_fig.add_trace(go.Scatter(
                x=data['timestamps'],
                y=data['prices'],
                mode='lines',
                name=region,
                line=dict(width=1.5, color=color, shape='spline', smoothing=1.2),
                opacity=0.8
            ))
        
        price_fig.update_layout(
            title="Price ($/MWh) - NEM Regions",
            title_font=dict(size=15, color='#334155', family='Arial', weight='bold'),
            xaxis_title="Time",
            yaxis_title="$/MWh",
            height=350,
            margin=dict(l=40, r=40, t=50, b=60),
            plot_bgcolor='#f8fafc',
            paper_bgcolor='white',
            xaxis=dict(
                gridcolor='#e2e8f0',
                type='date',
                tickformat='%d %b %Y\n%H:%M',
                tickangle=0
            ),
            yaxis=dict(gridcolor='#e2e8f0'),
            legend=dict(
                orientation="h", 
                yanchor="bottom", 
                y=1.02, 
                xanchor="right", 
                x=1,
                bgcolor='rgba(255,255,255,0.8)',
                bordercolor='#e2e8f0',
                borderwidth=1
            ),
            hovermode='x unified'
        )
        
        demand_fig = go.Figure()
        regions_demand = {}
        for row in demand_data:
            region = row[0]
            if region not in regions_demand:
                regions_demand[region] = {'timestamps': [], 'demands': []}
            regions_demand[region]['timestamps'].append(row[1])
            regions_demand[region]['demands'].append(float(row[2]) if row[2] else 0)
        
        for region, data in regions_demand.items():
            color = region_colors.get(region, '#64748b')
            demand_fig.add_trace(go.Scatter(
                x=data['timestamps'],
                y=data['demands'],
                mode='lines',
                name=region,
                line=dict(width=1.5, color=color, shape='spline', smoothing=1.0),
                opacity=0.8
            ))
        
        demand_fig.update_layout(
            title="Demand (MW) - NEM Regions",
            title_font=dict(size=15, color='#334155', family='Arial', weight='bold'),
            xaxis_title="Time",
            yaxis_title="MW",
            height=350,
            margin=dict(l=40, r=40, t=50, b=60),
            plot_bgcolor='#f8fafc',
            paper_bgcolor='white',
            xaxis=dict(
                gridcolor='#e2e8f0',
                type='date',
                tickformat='%d %b %Y\n%H:%M',
                tickangle=0
            ),
            yaxis=dict(gridcolor='#e2e8f0'),
            legend=dict(
                orientation="h", 
                yanchor="bottom", 
                y=1.02, 
                xanchor="right", 
                x=1,
                bgcolor='rgba(255,255,255,0.8)',
                bordercolor='#e2e8f0',
                borderwidth=1
            ),
            hovermode='x unified'
        )
        
        return price_fig, demand_fig
        
    except Exception as e:
        print(f"[ERROR] Failed to update market trends: {e}")
        empty_fig = go.Figure()
        empty_fig.update_layout(title="No data available")
        return empty_fig, empty_fig


def run_mqtt_subscriber():
    """Run MQTT subscriber in background thread."""
    global db_conn
    
    try:
        if db_conn is None:
            initialize_database()
        client_id = f"vcho0106_subscriber_{int(time.time())}"
        client = mqtt.Client(client_id=client_id, clean_session=True, protocol=mqtt.MQTTv311)
        client.on_connect = on_connect
        client.on_message = on_message
        
        print(f"[INFO] Connecting to MQTT broker at {MQTT_BROKER}:{MQTT_PORT}...")
        client.connect(MQTT_BROKER, MQTT_PORT, 60)
        
        print("[INFO] MQTT subscriber listening for messages...")
        client.loop_forever()
    
    except Exception as e:
        print(f"[ERROR] MQTT subscriber error: {e}")


def main():
    """Main entry point - runs both MQTT subscriber and Dash dashboard."""
    global db_conn
    
    try:
        initialize_database()
        
        print("[INFO] Starting MQTT subscriber in background thread...")
        mqtt_thread = threading.Thread(target=run_mqtt_subscriber, daemon=True)
        mqtt_thread.start()
        
        time.sleep(1)
    
        log = logging.getLogger('werkzeug')
        log.setLevel(logging.ERROR)
        
        app.run_server(debug=False, host='0.0.0.0', port=8050)
    
    except KeyboardInterrupt:
        print("\n[INFO] Shutting down...")
    except Exception as e:
        print(f"[ERROR] Unexpected error: {e}")
    finally:
        if db_conn:
            db_conn.close()
            print("[INFO] Database connection closed.")


if __name__ == "__main__":
    main()
