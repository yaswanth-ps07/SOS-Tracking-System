"""
=============================================================
  SOS & Emergency System - Core SOS Engine
=============================================================
  Orchestrates: Location → Alert → DB → Notification
=============================================================
"""

import logging
import datetime
from threading import Lock

from database        import (create_sos_alert, resolve_sos_alert,
                              get_active_alerts, get_all_alerts,
                              get_latest_location, authenticate_user)
from location_tracker import LocationTracker, get_current_location, get_address
from alerts           import AlertManager

logger    = logging.getLogger(__name__)
_sos_lock = Lock()

# ── In-memory registry of running trackers ────────────────────
_trackers: dict[int, LocationTracker] = {}


# ─────────────────────────────────────────────────────────────
# Tracker lifecycle
# ─────────────────────────────────────────────────────────────

def _on_geofence_breach(user_id: int, breaches: list, location: dict):
    """Callback fired when the user leaves a safe zone."""
    for breach in breaches:
        logger.warning("Geofence breach: user=%s zone=%s dist=%.0fm",
                       user_id, breach["name"], breach["distance"])
        AlertManager.send_geofence_alert(
            user_id   = user_id,
            user_name = f"User-{user_id}",
            lat       = location["latitude"],
            lon       = location["longitude"],
            fence_name= breach["name"],
            distance  = breach["distance"],
        )


def start_tracking(user_id: int, use_simulation: bool = True) -> LocationTracker:
    """Start (or restart) background tracking for a user."""
    if user_id in _trackers:
        _trackers[user_id].stop()

    tracker = LocationTracker(
        user_id            = user_id,
        use_simulation     = use_simulation,
        on_geofence_breach = _on_geofence_breach,
    )
    tracker.start()
    _trackers[user_id] = tracker
    logger.info("Tracking started for user_id=%s (sim=%s)", user_id, use_simulation)
    return tracker


def stop_tracking(user_id: int):
    """Stop background tracking for a user."""
    if user_id in _trackers:
        _trackers[user_id].stop()
        del _trackers[user_id]


def get_tracker(user_id: int) -> LocationTracker | None:
    return _trackers.get(user_id)


# ─────────────────────────────────────────────────────────────
# SOS trigger
# ─────────────────────────────────────────────────────────────

def trigger_sos(user_id: int, user_name: str,
                alert_type: str = "sos", message: str = "") -> dict:
    """
    Main entry point to fire an SOS alert.

    1. Grab latest location (from tracker cache, or fresh fetch).
    2. Persist alert to DB.
    3. Notify all emergency contacts.
    4. Return result summary.
    """
    with _sos_lock:
        # ── 1. Get location (priority: tracker cache → DB → real IP) ─────
        tracker  = _trackers.get(user_id)
        location = tracker.get_current() if tracker else None

        if not location:
            # Try last known location from DB (could be real browser GPS)
            db_loc = get_latest_location(user_id)
            if db_loc:
                location = {
                    "latitude":  db_loc["latitude"],
                    "longitude": db_loc["longitude"],
                    "altitude":  db_loc.get("altitude"),
                    "accuracy":  db_loc.get("accuracy"),
                    "speed":     db_loc.get("speed"),
                    "address":   db_loc.get("address",""),
                    "source":    "db-last-known",
                }

        if not location:
            # Final fallback: live IP-based location
            location = get_current_location(use_simulation=False)

        lat = location.get("latitude",  0.0)
        lon = location.get("longitude", 0.0)

        if not location.get("address"):
            location["address"] = get_address(lat, lon)

        # ── 2. Save alert to DB ───────────────────────────────
        alert_id = create_sos_alert(user_id, lat, lon, message, alert_type)

        # ── 3. Notify contacts ────────────────────────────────
        summary = AlertManager.send_sos_to_all_contacts(
            user_id    = user_id,
            user_name  = user_name,
            lat        = lat,
            lon        = lon,
            alert_type = alert_type,
            custom_msg = message,
        )

        result = {
            "alert_id"  : alert_id,
            "status"    : "triggered",
            "latitude"  : lat,
            "longitude" : lon,
            "address"   : location.get("address", ""),
            "alert_type": alert_type,
            "timestamp" : datetime.datetime.now().isoformat(),
            **summary,
        }
        logger.info("SOS triggered: %s", result)
        return result


def cancel_sos(alert_id: int) -> bool:
    """Resolve / cancel an active SOS alert."""
    try:
        resolve_sos_alert(alert_id)
        logger.info("SOS alert %s resolved.", alert_id)
        return True
    except Exception as exc:
        logger.error("Failed to resolve alert %s: %s", alert_id, exc)
        return False


# ─────────────────────────────────────────────────────────────
# Quick-status helpers
# ─────────────────────────────────────────────────────────────

def get_user_status(user_id: int) -> dict:
    tracker  = _trackers.get(user_id)
    location = (tracker.get_current() if tracker
                else get_latest_location(user_id))
    alerts   = get_active_alerts(user_id)
    return {
        "is_tracking"  : user_id in _trackers,
        "location"     : location,
        "active_alerts": alerts,
    }


def get_all_user_alerts(user_id: int, limit: int = 50) -> list:
    return get_all_alerts(user_id, limit)
