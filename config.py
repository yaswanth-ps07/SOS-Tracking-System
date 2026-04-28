"""
=============================================================
  SOS & Emergency Location Tracking System - Configuration
=============================================================
"""

import os

# ─── Database ────────────────────────────────────────────────
DATABASE_FILE = "sos_emergency.db"

# ─── SMS / Email (Twilio & SMTP) ────────────────────────────
TWILIO_ACCOUNT_SID  = os.getenv("TWILIO_ACCOUNT_SID",  "YOUR_TWILIO_SID")
TWILIO_AUTH_TOKEN   = os.getenv("TWILIO_AUTH_TOKEN",    "YOUR_TWILIO_TOKEN")
TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER",  "+1234567890")

SMTP_HOST     = os.getenv("SMTP_HOST",     "smtp.gmail.com")
SMTP_PORT     = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER     = os.getenv("SMTP_USER",     "your_email@gmail.com")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "your_app_password")

# ─── Location tracking ───────────────────────────────────────
LOCATION_UPDATE_INTERVAL = 5          # seconds between GPS polls
GEOFENCE_RADIUS_METERS   = 500        # default safe-zone radius

# ─── Web dashboard ───────────────────────────────────────────
FLASK_HOST   = "0.0.0.0"
FLASK_PORT   = 5000
FLASK_DEBUG  = False
SECRET_KEY   = os.getenv("SECRET_KEY", "sos-emergency-secret-key-2024")

# ─── Alert thresholds ────────────────────────────────────────
MAX_SOS_ALERTS_PER_HOUR  = 10
ALERT_COOLDOWN_SECONDS   = 30

# ─── Map defaults (Kolkata, India) ───────────────────────────
DEFAULT_LAT = 22.5726
DEFAULT_LON = 88.3639
DEFAULT_ZOOM = 13
