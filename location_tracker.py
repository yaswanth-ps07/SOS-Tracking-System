"""
=============================================================
  SOS & Emergency System - Location Tracker Module
=============================================================
  Provides:
    • GPS via gpsd (Linux/Raspberry Pi)
    • IP-based fallback (requests → ip-api.com)
    • Simulated GPS for development/testing
    • Reverse-geocoding with Nominatim
    • Geofence breach detection
    • Background tracking thread
=============================================================
"""

import math
import time
import threading
import datetime
import logging
import requests

from config import (
    LOCATION_UPDATE_INTERVAL,
    GEOFENCE_RADIUS_METERS,
    DEFAULT_LAT,
    DEFAULT_LON,
)
from database import save_location, get_geofences

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# 1.  Low-level GPS acquisition
# ─────────────────────────────────────────────────────────────

def get_gps_location_gpsd():
    """Query gpsd daemon for a GPS fix (requires gpsd + gps library)."""
    try:
        import gps as gpsd_lib          # pip install gps
        session = gpsd_lib.gps(mode=gpsd_lib.WATCH_ENABLE | gpsd_lib.WATCH_NEWSTYLE)
        report  = session.next()
        if report["class"] == "TPV":
            return {
                "latitude":  getattr(report, "lat",   None),
                "longitude": getattr(report, "lon",   None),
                "altitude":  getattr(report, "alt",   None),
                "speed":     getattr(report, "speed", None),
                "accuracy":  getattr(report, "epx",   None),
                "source":    "gpsd",
            }
    except Exception as exc:
        logger.debug("gpsd unavailable: %s", exc)
    return None


def get_ip_location():
    """Fallback: coarse location from public IP via ip-api.com."""
    try:
        resp = requests.get("http://ip-api.com/json/", timeout=5)
        data = resp.json()
        if data.get("status") == "success":
            return {
                "latitude":  data["lat"],
                "longitude": data["lon"],
                "altitude":  None,
                "speed":     None,
                "accuracy":  5000,          # ~5 km typical IP accuracy
                "source":    "ip-api",
                "city":      data.get("city", ""),
                "region":    data.get("regionName", ""),
                "country":   data.get("country", ""),
            }
    except Exception as exc:
        logger.warning("IP location failed: %s", exc)
    return None


def get_simulated_location(base_lat=DEFAULT_LAT, base_lon=DEFAULT_LON):
    """Return a slightly randomised position around a base coordinate (dev-only)."""
    import random
    return {
        "latitude":  base_lat  + random.uniform(-0.005, 0.005),
        "longitude": base_lon  + random.uniform(-0.005, 0.005),
        "altitude":  random.uniform(0, 50),
        "speed":     random.uniform(0, 30),
        "accuracy":  random.uniform(5, 20),
        "source":    "simulated",
    }


def get_current_location(use_simulation: bool = False):
    """Return the best available location dict."""
    if use_simulation:
        return get_simulated_location()
    loc = get_gps_location_gpsd()
    if loc and loc["latitude"]:
        return loc
    return get_ip_location() or get_simulated_location()


# ─────────────────────────────────────────────────────────────
# 2.  Reverse geocoding
# ─────────────────────────────────────────────────────────────

def get_address(lat: float, lon: float) -> str:
    """Human-readable address from coordinates via Nominatim."""
    try:
        url    = "https://nominatim.openstreetmap.org/reverse"
        params = {"lat": lat, "lon": lon, "format": "json"}
        headers= {"User-Agent": "SOS-Emergency-Tracker/1.0"}
        resp   = requests.get(url, params=params, headers=headers, timeout=5)
        data   = resp.json()
        return data.get("display_name", f"{lat:.6f}, {lon:.6f}")
    except Exception as exc:
        logger.warning("Reverse geocode failed: %s", exc)
        return f"{lat:.6f}, {lon:.6f}"


# ─────────────────────────────────────────────────────────────
# 3.  Geofence & distance utilities
# ─────────────────────────────────────────────────────────────

def haversine_distance(lat1, lon1, lat2, lon2) -> float:
    """Return distance in **metres** between two lat/lon points."""
    R   = 6_371_000                         # Earth radius metres
    φ1  = math.radians(lat1)
    φ2  = math.radians(lat2)
    Δφ  = math.radians(lat2 - lat1)
    Δλ  = math.radians(lon2 - lon1)
    a   = math.sin(Δφ/2)**2 + math.cos(φ1)*math.cos(φ2)*math.sin(Δλ/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def check_geofence_breaches(user_id: int, lat: float, lon: float) -> list:
    """Return list of geofences the user has left."""
    breaches = []
    for fence in get_geofences(user_id):
        dist = haversine_distance(lat, lon, fence["latitude"], fence["longitude"])
        if dist > fence["radius"]:
            breaches.append({**fence, "distance": round(dist, 1)})
    return breaches


def get_google_maps_url(lat: float, lon: float) -> str:
    return f"https://www.google.com/maps?q={lat},{lon}"


def get_osm_url(lat: float, lon: float) -> str:
    return f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}&zoom=15"


# ─────────────────────────────────────────────────────────────
# 4.  Background tracking thread
# ─────────────────────────────────────────────────────────────

class LocationTracker:
    """
    Continuously polls for location, saves to DB, and fires
    `on_geofence_breach` callback when user exits a safe zone.
    """

    def __init__(self, user_id: int, use_simulation: bool = False,
                 interval: int = LOCATION_UPDATE_INTERVAL,
                 on_geofence_breach=None):
        self.user_id            = user_id
        self.use_simulation     = use_simulation
        self.interval           = interval
        self.on_geofence_breach = on_geofence_breach   # callable(user_id, breach_info)

        self._thread   = None
        self._stop_evt = threading.Event()
        self.current   = None                          # latest location dict
        self.history   = []                            # in-memory ring buffer

    # ── Public API ────────────────────────────────────────────

    def start(self):
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        logger.info("[Tracker] Started for user_id=%s", self.user_id)

    def stop(self):
        self._stop_evt.set()
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("[Tracker] Stopped for user_id=%s", self.user_id)

    def get_current(self):
        return self.current

    def get_history(self, n: int = 20):
        return self.history[-n:]

    # ── Internal ──────────────────────────────────────────────

    def _run(self):
        while not self._stop_evt.is_set():
            try:
                loc = get_current_location(self.use_simulation)
                if loc and loc.get("latitude"):
                    lat, lon = loc["latitude"], loc["longitude"]
                    address  = get_address(lat, lon)
                    loc["address"]   = address
                    loc["timestamp"] = datetime.datetime.now().isoformat()
                    self.current = loc

                    # Buffer last 500 points in memory
                    self.history.append(loc)
                    if len(self.history) > 500:
                        self.history.pop(0)

                    # Persist to DB
                    save_location(
                        self.user_id, lat, lon,
                        altitude = loc.get("altitude"),
                        accuracy = loc.get("accuracy"),
                        speed    = loc.get("speed"),
                        address  = address,
                    )

                    # Geofence check
                    breaches = check_geofence_breaches(self.user_id, lat, lon)
                    if breaches and self.on_geofence_breach:
                        self.on_geofence_breach(self.user_id, breaches, loc)

            except Exception as exc:
                logger.error("[Tracker] Error: %s", exc)

            self._stop_evt.wait(self.interval)
