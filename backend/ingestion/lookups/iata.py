"""
lookups/iata.py — Airport coordinates for distance calculation

Why we need this:
Corporate travel exports (Concur/Navan) give you IATA codes (BOM, DEL, LHR)
but not distances. GHG Protocol and DEFRA emission factors for air travel
require distance. We compute great-circle distance using haversine formula.

Source: IATA public airport database (curated subset).
Coverage: Major Indian airports + top 30 international hubs.
Gap: Unknown codes get flagged with TRAVEL_UNKNOWN_AIRPORT.

In production: use a full airport database (OurAirports.com data, ~7500 airports).
"""

import math

# IATA code → (latitude, longitude, city_name)
AIRPORT_COORDS = {
    # India — primary
    'BOM': (19.0896, 72.8656, 'Mumbai'),
    'DEL': (28.5562, 77.1000, 'Delhi'),
    'BLR': (13.1979, 77.7063, 'Bangalore'),
    'MAA': (12.9941, 80.1709, 'Chennai'),
    'CCU': (22.6547, 88.4467, 'Kolkata'),
    'HYD': (17.2403, 78.4294, 'Hyderabad'),
    'PNQ': (18.5822, 73.9197, 'Pune'),
    'AMD': (23.0726, 72.6347, 'Ahmedabad'),
    'COK': (10.1520, 76.3919, 'Kochi'),
    'GAU': (26.1061, 91.5859, 'Guwahati'),
    'IXC': (30.6735, 76.7885, 'Chandigarh'),
    'JAI': (26.8242, 75.8122, 'Jaipur'),
    'NAG': (21.0922, 79.0472, 'Nagpur'),
    'PAT': (25.5913, 85.0880, 'Patna'),
    'LKO': (26.7606, 80.8893, 'Lucknow'),
    'VNS': (25.4524, 82.8593, 'Varanasi'),
    'TRV': (8.4821, 76.9201, 'Thiruvananthapuram'),
    'IXM': (9.8345, 78.0934, 'Madurai'),
    'IDR': (22.7218, 75.8011, 'Indore'),
    'BBI': (20.2444, 85.8178, 'Bhubaneswar'),
    'VTZ': (17.7212, 83.2245, 'Visakhapatnam'),
    'SXR': (33.9871, 74.7742, 'Srinagar'),
    'DIB': (27.4839, 94.9127, 'Dibrugarh'),
    'IMF': (24.7600, 93.8967, 'Imphal'),
    'IXB': (26.6812, 88.3286, 'Bagdogra'),

    # Middle East
    'DXB': (25.2532, 55.3657, 'Dubai'),
    'AUH': (24.4330, 54.6511, 'Abu Dhabi'),
    'DOH': (25.2731, 51.6081, 'Doha'),
    'RUH': (24.9576, 46.6988, 'Riyadh'),

    # Asia-Pacific
    'SIN': (1.3644, 103.9915, 'Singapore'),
    'KUL': (2.7456, 101.7072, 'Kuala Lumpur'),
    'BKK': (13.6811, 100.7472, 'Bangkok'),
    'HKG': (22.3080, 113.9185, 'Hong Kong'),
    'NRT': (35.7648, 140.3864, 'Tokyo Narita'),
    'SYD': (-33.9399, 151.1753, 'Sydney'),
    'MEL': (-37.6690, 144.8410, 'Melbourne'),
    'PEK': (40.0799, 116.6031, 'Beijing'),
    'PVG': (31.1434, 121.8052, 'Shanghai Pudong'),

    # Europe
    'LHR': (51.4775, -0.4614, 'London Heathrow'),
    'CDG': (49.0097, 2.5479, 'Paris CDG'),
    'FRA': (50.0379, 8.5622, 'Frankfurt'),
    'AMS': (52.3086, 4.7639, 'Amsterdam'),
    'ZRH': (47.4647, 8.5492, 'Zurich'),
    'MAD': (40.4936, -3.5668, 'Madrid'),
    'FCO': (41.8003, 12.2389, 'Rome Fiumicino'),
    'MUC': (48.3537, 11.7750, 'Munich'),

    # North America
    'JFK': (40.6413, -73.7781, 'New York JFK'),
    'EWR': (40.6895, -74.1745, 'Newark'),
    'LAX': (33.9425, -118.4081, 'Los Angeles'),
    'ORD': (41.9742, -87.9073, 'Chicago O\'Hare'),
    'SFO': (37.6213, -122.3790, 'San Francisco'),
    'YYZ': (43.6777, -79.6248, 'Toronto'),
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Great-circle distance in km between two lat/lon points.
    This is what DEFRA/ICAO use for air travel emission calculations.
    Not actual flight path distance (which is longer), but the standard proxy.
    """
    R = 6371.0  # Earth radius in km
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def get_flight_distance_km(origin_iata: str, dest_iata: str) -> tuple:
    """
    Returns (distance_km, error_message).
    error_message is None if successful.
    """
    origin = AIRPORT_COORDS.get(origin_iata.upper())
    dest = AIRPORT_COORDS.get(dest_iata.upper())

    if not origin:
        return None, f"Unknown IATA code: {origin_iata}"
    if not dest:
        return None, f"Unknown IATA code: {dest_iata}"

    dist = haversine_km(origin[0], origin[1], dest[0], dest[1])
    return round(dist, 1), None


def classify_flight(distance_km: float) -> str:
    """
    DEFRA classification for flight emission factors.
    Domestic: <500km. Short-haul: 500-3700km. Long-haul: >3700km.
    This affects which emission factor gets applied (different cabin class multipliers too).
    """
    if distance_km < 500:
        return 'domestic'
    elif distance_km < 3700:
        return 'short_haul'
    else:
        return 'long_haul'
