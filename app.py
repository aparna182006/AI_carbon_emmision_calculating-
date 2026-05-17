from flask import Flask, request, jsonify
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

vehicles = {
    "diesel":   {"eff": 15,  "co2_per_litre": 2.68},
    "petrol":   {"eff": 18,  "co2_per_litre": 2.31},
    "hybrid":   {"eff": 25,  "co2_per_litre": 2.31},
    "electric": {"eff": None, "co2_per_litre": 0},
}

def geocode(place_name):
    """Convert a city/place name to longitude,latitude using Nominatim (OpenStreetMap)."""
    url = "https://nominatim.openstreetmap.org/search"
    params = {"q": place_name, "format": "json", "limit": 1}
    headers = {"User-Agent": "CarbonFleetTracker/1.0"}
    try:
        res = requests.get(url, params=params, headers=headers, timeout=10)
        data = res.json()
        if not data:
            raise ValueError(f"Could not find location: '{place_name}'")
        lat = data[0]["lat"]
        lon = data[0]["lon"]
        return f"{lon},{lat}"
    except requests.RequestException as e:
        raise ConnectionError(f"Geocoding service error: {e}")

def get_distance(start_coords, end_coords):
    url = (
        f"https://router.project-osrm.org/route/v1/driving/"
        f"{start_coords};{end_coords}?overview=false"
    )
    try:
        res = requests.get(url, timeout=10)
        data = res.json()
        if data.get("code") != "Ok":
            raise ValueError(f"OSRM error: {data.get('message', 'unknown error')}")
        return data["routes"][0]["distance"] / 1000
    except requests.RequestException as e:
        raise ConnectionError(f"Routing service error: {e}")

@app.route("/calculate", methods=["POST"])
def calculate():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "Request body must be JSON"}), 400

    missing = [f for f in ["start", "end", "vehicle"] if f not in data]
    if missing:
        return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400

    vehicle = data["vehicle"].lower()
    if vehicle not in vehicles:
        return jsonify({"error": f"Unknown vehicle '{vehicle}'"}), 400

    try:
        start_coords = geocode(data["start"])
        end_coords   = geocode(data["end"])
    except (ValueError, ConnectionError) as e:
        return jsonify({"error": str(e)}), 502

    try:
        distance = get_distance(start_coords, end_coords)
    except (ValueError, ConnectionError) as e:
        return jsonify({"error": str(e)}), 502

    if vehicle == "electric":
        kwh_used = distance * 0.2
        carbon   = kwh_used * 0.233
        return jsonify({
            "distance_km": round(distance, 2),
            "fuel_used_litres": 0,
            "consumption": {"value": round(kwh_used, 3), "unit": "kWh"},
            "carbon_emission_kg": round(carbon, 3),
            "vehicle": vehicle,
        })
    else:
        v = vehicles[vehicle]
        fuel   = distance / v["eff"]
        carbon = fuel * v["co2_per_litre"]
        return jsonify({
            "distance_km": round(distance, 2),
            "fuel_used_litres": round(fuel, 3),
            "consumption": {"value": round(fuel, 3), "unit": "litres"},
            "carbon_emission_kg": round(carbon, 3),
            "vehicle": vehicle,
        })

if __name__ == "__main__":
    app.run(debug=True)
