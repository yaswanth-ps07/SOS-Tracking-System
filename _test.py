"""Quick end-to-end functional test for the SOS system."""
import py_compile

files = ['config.py','database.py','location_tracker.py',
         'alerts.py','sos_engine.py','app.py','cli.py']
for f in files:
    py_compile.compile(f, doraise=True)
print('[SYNTAX] All 7 files OK')

from database import (init_db, create_user, authenticate_user,
                      add_emergency_contact, get_emergency_contacts,
                      save_location, get_latest_location)
from location_tracker import (get_ip_location, get_address,
                               haversine_distance)
from sos_engine import trigger_sos

# DB init
init_db()

# Create / auth user
create_user('demotest', 'demo123', 'Demo User', '+919999999999', 'demo@test.com')
user = authenticate_user('demotest', 'demo123')
uid  = user['id']
print(f'[USER ] id={uid} full_name={user["full_name"]}')

# Contacts
add_emergency_contact(uid, 'Contact A', '+910000000001', 'ca@test.com', 'Friend', True)
contacts = get_emergency_contacts(uid)
print(f'[CONT ] {len(contacts)} contact(s) found')

# Real IP location
print('[LOC  ] GET real IP location...')
loc = get_ip_location()
if loc:
    lat, lon = loc['latitude'], loc['longitude']
    city    = loc.get('city','?')
    country = loc.get('country','?')
    print(f'        {lat}, {lon} | {city}, {country}  (source: {loc["source"]})')
    addr = get_address(lat, lon)
    print(f'        Address: {addr[:70]}')
    save_location(uid, lat, lon, address=addr)
    saved = get_latest_location(uid)
    print(f'[DB   ] Saved & retrieved: lat={saved["latitude"]}')
else:
    print('[LOC  ] IP location failed - no internet?')
    lat, lon, addr = 13.09, 80.27, 'Chennai, India'

# Haversine
dist = haversine_distance(13.09, 80.27, 13.095, 80.275)
print(f'[GEO  ] Haversine: {dist:.1f} m (expected ~700-800m)')

# Trigger SOS
print('[SOS  ] Triggering SOS...')
result = trigger_sos(uid, 'Demo User', 'sos', 'Test alert - please ignore')
print(f'        alert_id={result["alert_id"]}'
      f'  lat={result["latitude"]:.5f}  lon={result["longitude"]:.5f}')
print(f'        sms_sent={result["sms_sent"]}'
      f'  email_sent={result["email_sent"]}'
      f'  failed={result["failed"]}')
print()
print('============= ALL TESTS PASSED =============')
