"""
=============================================================
  SOS & Emergency System - Interactive Command-Line Interface
=============================================================
  Usage:  python cli.py
=============================================================
"""

import sys
import time
import logging
from database       import (init_db, create_user, authenticate_user,
                             add_emergency_contact, get_emergency_contacts,
                             add_geofence, get_geofences,
                             get_location_history)
from location_tracker import (get_current_location, get_address,
                               haversine_distance, get_google_maps_url,
                               LocationTracker)
from sos_engine     import (trigger_sos, cancel_sos,
                             start_tracking, stop_tracking,
                             get_user_status)
from alerts         import AlertManager

logging.basicConfig(level=logging.WARNING)   # suppress noise in CLI mode


# ─── Colour helpers (ANSI) ────────────────────────────────────
def red(t):    return f"\033[91m{t}\033[0m"
def green(t):  return f"\033[92m{t}\033[0m"
def yellow(t): return f"\033[93m{t}\033[0m"
def bold(t):   return f"\033[1m{t}\033[0m"
def cyan(t):   return f"\033[96m{t}\033[0m"

BANNER = """
\033[91m+--------------------------------------------------+\033[0m
\033[91m|\033[0m \033[1m[!] SOS & EMERGENCY LOCATION TRACKER [!]\033[0m          \033[91m|\033[0m
\033[91m|\033[0m      Emergency Response & GPS Tracking System    \033[91m|\033[0m
\033[91m+--------------------------------------------------+\033[0m
"""


# ─────────────────────────────────────────────────────────────
# Menus
# ─────────────────────────────────────────────────────────────

MAIN_MENU = f"""
{bold('--- MAIN MENU ---')}
  {red('[1]')} Trigger SOS Alert
  {yellow('[2]')} Get Current Location
  {cyan('[3]')} View Location History
  {green('[4]')} Manage Emergency Contacts
  {cyan('[5]')} Manage Geofences
  {yellow('[6]')} View Active Alerts
  {cyan('[7]')} Start Live Tracking
  {green('[8]')} Cancel an Alert
  {red('[0]')} Exit
"""

ALERT_TYPES = {
    "1": "sos",
    "2": "medical",
    "3": "fire",
    "4": "police",
}


def prompt(label: str, default: str = "") -> str:
    val = input(f"  {bold(label)}: ").strip()
    return val or default


def separator():
    print(cyan("-" * 52))


# ─────────────────────────────────────────────────────────────
# Feature handlers
# ─────────────────────────────────────────────────────────────

def menu_trigger_sos(user: dict):
    print(f"\n{red('[!] TRIGGER SOS ALERT')}")
    separator()
    print(f"  {red('[1]')} SOS (General)")
    print(f"  {red('[2]')} Medical Emergency")
    print(f"  {red('[3]')} Fire")
    print(f"  {red('[4]')} Police")
    choice      = prompt("Alert type (default=1)", "1")
    alert_type  = ALERT_TYPES.get(choice, "sos")
    message     = prompt("Custom message (optional)")

    print(f"\n  {yellow('Fetching real location via IP...')}")
    result = trigger_sos(
        user_id    = user["id"],
        user_name  = user.get("full_name") or user["username"],
        alert_type = alert_type,
        message    = message,
    )
    separator()
    print(f"  {green('[OK] SOS Alert Triggered!')}")
    print(f"  Alert ID  : {bold(str(result['alert_id']))}")
    print(f"  Location  : {result['latitude']:.6f}, {result['longitude']:.6f}")
    print(f"  Address   : {result.get('address','N/A')}")
    print(f"  Map       : {get_google_maps_url(result['latitude'], result['longitude'])}")
    print(f"  SMS sent  : {result.get('sms_sent', 0)}")
    print(f"  Emails    : {result.get('email_sent', 0)}")
    separator()


def menu_get_location(_user: dict):
    print(f"\n{cyan('[GPS] CURRENT LOCATION')}")
    separator()
    print(f"  {yellow('Fetching real location via IP...')}", end="", flush=True)
    loc = get_current_location(use_simulation=False)   # real IP-based location
    print("\r" + " " * 40 + "\r", end="")
    if not loc:
        print(f"  {red('Could not determine location.')}")
        return
    lat, lon = loc["latitude"], loc["longitude"]
    address  = get_address(lat, lon)
    separator()
    print(f"  Latitude  : {bold(f'{lat:.6f}')}")
    print(f"  Longitude : {bold(f'{lon:.6f}')}")
    print(f"  Altitude  : {loc.get('altitude', 'N/A')} m")
    print(f"  Speed     : {loc.get('speed', 'N/A')} km/h")
    print(f"  Accuracy  : +/-{loc.get('accuracy', 'N/A')} m")
    print(f"  Source    : {loc.get('source', '?')}")
    if loc.get('city'):  print(f"  City      : {loc['city']}, {loc.get('region','')}, {loc.get('country','')}")
    print(f"  Address   : {address}")
    print(f"  Maps URL  : {get_google_maps_url(lat, lon)}")
    separator()


def menu_location_history(user: dict):
    print(f"\n{cyan('[MAP] LOCATION HISTORY')}")
    separator()
    limit = int(prompt("How many entries? (default=10)", "10"))
    rows  = get_location_history(user["id"], limit)
    if not rows:
        print(f"  {yellow('No history found. Use option [7] to start tracking first.')}")
        return
    separator()
    for r in rows:
        ts  = str(r['timestamp'])[:19]
        adr = str(r.get('address', ''))[:50]
        print(f"  [{ts}]  {r['latitude']:.5f}, {r['longitude']:.5f}  |  {adr}")
    separator()


def menu_contacts(user: dict):
    while True:
        print(f"\n{green('[CONTACTS] EMERGENCY CONTACTS')}")
        separator()
        contacts = get_emergency_contacts(user["id"])
        if contacts:
            for i, c in enumerate(contacts, 1):
                primary = green("[PRIMARY]") if c.get("is_primary") else ""
                email_s = c.get('email') or '-'
                print(f"  [{i}] {c['name']} | {c['phone']} | {email_s} {primary}")
        else:
            print(f"  {yellow('No contacts yet.')}")
        separator()
        print(f"  {green('[A]')} Add contact   {red('[B]')} Back")
        choice = prompt("Choice").upper()
        if choice == "A":
            name       = prompt("Full Name")
            phone      = prompt("Phone (+91XXXXXXXXXX)")
            email      = prompt("Email (optional)")
            relation   = prompt("Relation (optional)")
            is_primary = prompt("Set as primary? [y/N]").lower() == "y"
            add_emergency_contact(user["id"], name, phone, email, relation, is_primary)
            print(f"  {green('Contact added!')}")
        else:
            break


def menu_geofences(user: dict):
    while True:
        print(f"\n{cyan('[ZONES] GEOFENCES (safe zones)')}")
        separator()
        fences = get_geofences(user["id"])
        if fences:
            for f in fences:
                print(f"  {f['name']} | {f['latitude']:.5f},{f['longitude']:.5f} | R={f['radius']}m")
        else:
            print(f"  {yellow('No geofences defined.')}")
        separator()
        print(f"  {green('[A]')} Add geofence  {cyan('[C]')} Check my position  {red('[B]')} Back")
        choice = prompt("Choice").upper()
        if choice == "A":
            name = prompt("Zone Name")
            lat  = float(prompt("Latitude"))
            lon  = float(prompt("Longitude"))
            rad  = float(prompt("Radius (metres)", "500"))
            add_geofence(user["id"], name, lat, lon, rad)
            print(f"  {green('Geofence added!')}")
        elif choice == "C":
            print(f"  {yellow('Fetching real location...')}")
            loc = get_current_location(use_simulation=False)   # real IP
            if loc:
                lat, lon = loc["latitude"], loc["longitude"]
                print(f"  Your position: {lat:.5f}, {lon:.5f}\n")
                for f in fences:
                    dist = haversine_distance(lat, lon, f["latitude"], f["longitude"])
                    inside = dist <= f["radius"]
                    status = green("[INSIDE] ") if inside else red("[OUTSIDE]")
                    print(f"  {status} {f['name']}  ({dist:.0f} m from centre)")
        else:
            break


def menu_active_alerts(user: dict):
    from database import get_active_alerts
    print(f"\n{yellow('[ALERTS] ACTIVE ALERTS')}")
    separator()
    alerts = get_active_alerts(user["id"])
    if not alerts:
        print(f"  {green('[OK] No active alerts.')}")
    else:
        for a in alerts:
            print(f"  ID={a['id']} | {red(a['alert_type'].upper())} | {a['created_at']}")
            print(f"     Location: {a['latitude']:.5f}, {a['longitude']:.5f}")
            print(f"     Map:      {get_google_maps_url(a['latitude'], a['longitude'])}")
    separator()


def menu_live_tracking(user: dict):
    print(f"\n{cyan('[TRACK] LIVE TRACKING (real IP location)')}")
    separator()
    print(f"  {yellow('Starting live tracking (updates every 10s)... press Ctrl+C to stop.')}")
    tracker = start_tracking(user["id"], use_simulation=False)  # real IP location
    try:
        while True:
            time.sleep(10)
            loc = tracker.get_current()
            if loc:
                ts  = str(loc.get('timestamp', ''))[:19]
                adr = str(loc.get('address', ''))[:45]
                print(f"  [{ts}]  "
                      f"{loc['latitude']:.6f}, {loc['longitude']:.6f}  |  "
                      f"{loc.get('source','?')}  |  {adr}")
            else:
                print(f"  {yellow('Waiting for first location fix...')}")
    except KeyboardInterrupt:
        stop_tracking(user["id"])
        print(f"  {yellow('Tracking stopped.')}", flush=True)


def menu_cancel_alert(_user: dict):
    print(f"\n{red('[X] CANCEL ALERT')}")
    separator()
    alert_id = prompt("Enter Alert ID to cancel")
    if alert_id.isdigit():
        ok = cancel_sos(int(alert_id))
        if ok:
            print(f"  {green('Alert ' + alert_id + ' cancelled successfully.')}")
        else:
            print(f"  {red('Failed to cancel alert ' + alert_id + '.')}")
    else:
        print(f"  {red('Invalid ID. Please enter a number.')}")


# ─────────────────────────────────────────────────────────────
# Login / register
# ─────────────────────────────────────────────────────────────

def login_screen() -> dict:
    while True:
        print(f"\n  {bold('[1]')} Login   {bold('[2]')} Register   {bold('[0]')} Exit")
        choice = prompt("Choice")
        if choice == "0":
            sys.exit(0)
        elif choice == "1":
            uname = prompt("Username")
            pw    = prompt("Password")
            user  = authenticate_user(uname, pw)
            if user:
                display_name = user["full_name"] or user["username"]
                print(f"\n  {green('Welcome, ' + display_name + '!')}")
                return user
            print(f"  {red('Invalid credentials. Try again.')}")
        elif choice == "2":
            uname = prompt("Username")
            pw    = prompt("Password")
            name  = prompt("Full Name")
            phone = prompt("Phone (+91XXXXXXXXXX)")
            email = prompt("Email (for alert emails)")
            ok, msg = create_user(uname, pw, name, phone, email)
            if ok:
                print(f"  {green(msg + ' Now please login.')}")
            else:
                print(f"  {red(msg)}")


# ─────────────────────────────────────────────────────────────
# Main loop
# ─────────────────────────────────────────────────────────────

def main():
    init_db()
    print(BANNER)
    user = login_screen()

    HANDLERS = {
        "1": menu_trigger_sos,
        "2": menu_get_location,
        "3": menu_location_history,
        "4": menu_contacts,
        "5": menu_geofences,
        "6": menu_active_alerts,
        "7": menu_live_tracking,
        "8": menu_cancel_alert,
    }

    while True:
        print(MAIN_MENU)
        choice = prompt("Enter choice").strip()
        if choice == "0":
            print(f"\n  {green('Stay safe! Goodbye.')}\n")
            sys.exit(0)
        handler = HANDLERS.get(choice)
        if handler:
            handler(user)
        else:
            print(f"  {red('Invalid option. Enter a number from the menu.')}")


if __name__ == "__main__":
    main()
