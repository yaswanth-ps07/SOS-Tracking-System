"""
=============================================================
  SOS & Emergency System - Flask Web Dashboard  (v2 - REAL GPS)
=============================================================
  New in v2:
   • POST /location/update  — browser posts real GPS coords
   • JS uses navigator.geolocation.watchPosition() for live GPS
   • Map auto-centres on real device location
   • SOS always uses the latest real browser-sent location
=============================================================
"""

import logging
from functools import wraps
from flask import (Flask, request, jsonify, session,
                   render_template_string)

from config     import FLASK_HOST, FLASK_PORT, FLASK_DEBUG, SECRET_KEY
from database   import (init_db, create_user, authenticate_user,
                        add_emergency_contact, get_emergency_contacts,
                        add_geofence, get_geofences,
                        get_location_history, save_location)
from sos_engine import (trigger_sos, cancel_sos, start_tracking,
                        stop_tracking, get_user_status, get_all_user_alerts,
                        _trackers)
from location_tracker import get_address, check_geofence_breaches

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s  %(levelname)-8s  %(message)s")

app = Flask(__name__)
app.secret_key = SECRET_KEY


# ─────────────────────────────────────────────────────────────
# Auth decorator
# ─────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error": "Not authenticated"}), 401
        return f(*args, **kwargs)
    return wrapper


# ─────────────────────────────────────────────────────────────
# HTML Dashboard
# ─────────────────────────────────────────────────────────────

DASHBOARD_HTML = r"""
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>SOS | Emergency Location Tracker</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700;900&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <style>
    :root{--red:#ff3b3b;--orange:#ff7a00;--dark:#0d0d14;--card:#16161f;
          --border:#2a2a3a;--text:#e8e8f0;--muted:#7a7a9a;--green:#22c55e;--blue:#3b82f6;}
    *{box-sizing:border-box;margin:0;padding:0;}
    body{font-family:'Inter',sans-serif;background:var(--dark);color:var(--text);min-height:100vh;}

    .layout{display:flex;height:100vh;overflow:hidden;}
    .sidebar{width:260px;background:var(--card);border-right:1px solid var(--border);
             display:flex;flex-direction:column;flex-shrink:0;}
    .logo{padding:20px;border-bottom:1px solid var(--border);}
    .logo h1{font-size:1.15rem;font-weight:900;letter-spacing:-.3px;color:var(--red);}
    .logo small{color:var(--muted);font-size:.78rem;}
    .user-badge{padding:10px 20px;background:#1e1e2e;font-size:.82rem;color:var(--muted);}
    nav{flex:1;overflow-y:auto;padding:10px 0;}
    nav a{display:block;padding:11px 20px;color:var(--muted);text-decoration:none;
          font-size:.9rem;border-left:3px solid transparent;transition:.15s;cursor:pointer;}
    nav a:hover,nav a.active{color:var(--text);background:#1e1e2e;border-left-color:var(--red);}
    .gps-chip{margin:12px 16px;padding:8px 14px;border-radius:8px;background:#1e1e2e;
              border:1px solid var(--border);font-size:.78rem;color:var(--muted);}
    .gps-chip .dot{width:8px;height:8px;border-radius:50%;display:inline-block;
                   margin-right:6px;background:#888;}
    .gps-chip .dot.active{background:var(--green);animation:blink 1.5s infinite;}
    @keyframes blink{0%,100%{opacity:1;}50%{opacity:.3;}}

    .main{flex:1;display:flex;flex-direction:column;overflow:hidden;}
    .topbar{padding:12px 22px;border-bottom:1px solid var(--border);display:flex;
            align-items:center;justify-content:space-between;background:var(--card);}
    .content{flex:1;overflow-y:auto;padding:22px;}

    .sos-btn{background:linear-gradient(135deg,var(--red),var(--orange));
             color:#fff;border:none;border-radius:16px;padding:22px 40px;
             font-size:1.5rem;font-weight:900;cursor:pointer;width:100%;
             box-shadow:0 0 40px rgba(255,59,59,.4);animation:pulse 2s infinite;transition:.2s;}
    .sos-btn:hover{transform:scale(1.03);box-shadow:0 0 60px rgba(255,59,59,.7);}
    @keyframes pulse{0%,100%{box-shadow:0 0 40px rgba(255,59,59,.4);}
                     50%{box-shadow:0 0 55px rgba(255,59,59,.75);}}

    .card{background:var(--card);border:1px solid var(--border);border-radius:14px;
          padding:20px;margin-bottom:16px;}
    .card h3{font-size:.82rem;text-transform:uppercase;letter-spacing:1px;
             color:var(--muted);margin-bottom:14px;}
    .grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px;}
    .grid3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:16px;}
    .grid4{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;}

    .stat{background:var(--card);border:1px solid var(--border);border-radius:14px;
          padding:16px;text-align:center;}
    .stat .val{font-size:1.8rem;font-weight:900;color:var(--red);}
    .stat .val.green{color:var(--green);}
    .stat .val.blue{color:var(--blue);}
    .stat .lbl{font-size:.75rem;color:var(--muted);margin-top:4px;}

    #map{height:340px;border-radius:12px;overflow:hidden;border:1px solid var(--border);}

    input,select,textarea{width:100%;padding:10px 14px;background:#1e1e2e;
      border:1px solid var(--border);border-radius:8px;color:var(--text);
      font-size:.88rem;outline:none;font-family:inherit;}
    input:focus,select:focus,textarea:focus{border-color:var(--red);}
    label{font-size:.8rem;color:var(--muted);display:block;margin-bottom:4px;}
    .form-row{margin-bottom:12px;}
    .btn{padding:9px 20px;border:none;border-radius:8px;cursor:pointer;
         font-size:.88rem;font-weight:600;font-family:inherit;transition:.15s;}
    .btn-red{background:var(--red);color:#fff;}
    .btn-green{background:var(--green);color:#fff;}
    .btn-blue{background:var(--blue);color:#fff;}
    .btn-outline{background:transparent;border:1px solid var(--border);color:var(--text);}
    .btn:hover{opacity:.85;transform:translateY(-1px);}

    .badge{display:inline-block;padding:2px 9px;border-radius:20px;font-size:.72rem;font-weight:600;}
    .badge-green{background:#14532d;color:#4ade80;}
    .badge-red{background:#7f1d1d;color:#fca5a5;}
    .badge-yellow{background:#713f12;color:#fde68a;}
    .badge-blue{background:#1e3a5f;color:#93c5fd;}

    table{width:100%;border-collapse:collapse;font-size:.85rem;}
    th{text-align:left;padding:9px 12px;background:#1e1e2e;color:var(--muted);font-weight:600;}
    td{padding:9px 12px;border-top:1px solid var(--border);}
    tr:hover td{background:#1e1e2e;}

    .overlay{position:fixed;inset:0;background:rgba(0,0,0,.88);
             display:flex;align-items:center;justify-content:center;z-index:9999;}
    .auth-box{background:var(--card);border:1px solid var(--border);border-radius:20px;
              padding:38px;width:370px;text-align:center;}
    .auth-box h2{font-size:1.5rem;font-weight:900;margin-bottom:4px;}
    .auth-box p{color:var(--muted);font-size:.88rem;margin-bottom:24px;}
    .tab-btn{background:transparent;border:none;color:var(--muted);padding:7px 18px;
             cursor:pointer;font-size:.88rem;border-bottom:2px solid transparent;font-family:inherit;}
    .tab-btn.active{color:var(--text);border-bottom-color:var(--red);}
    #msg{margin-top:12px;font-size:.85rem;padding:9px;border-radius:8px;display:none;}
    .msg-err{background:#7f1d1d;color:#fca5a5;}
    .msg-ok{background:#14532d;color:#4ade80;}

    .alert-type-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px;}
    .type-btn{padding:14px;border:2px solid var(--border);border-radius:12px;
              background:transparent;color:var(--text);cursor:pointer;font-family:inherit;
              font-size:.9rem;font-weight:600;transition:.15s;text-align:center;}
    .type-btn:hover,.type-btn.selected{border-color:var(--red);background:rgba(255,59,59,.1);}
    .type-btn .icon{font-size:1.5rem;display:block;margin-bottom:4px;}
  </style>
</head>
<body>

<!-- Auth overlay -->
<div class="overlay" id="authOverlay">
  <div class="auth-box">
    <div style="font-size:2.8rem;margin-bottom:8px">&#x1F6A8;</div>
    <h2>SOS Tracker</h2>
    <p>Emergency Location System</p>
    <div style="margin-bottom:20px">
      <button class="tab-btn active" id="tab-login" onclick="showTab('login')">Login</button>
      <button class="tab-btn" id="tab-register" onclick="showTab('register')">Register</button>
    </div>

    <div id="loginForm">
      <div class="form-row"><label>Username</label><input id="l_user" placeholder="username" autocomplete="username"></div>
      <div class="form-row"><label>Password</label><input id="l_pass" type="password" placeholder="password" autocomplete="current-password"></div>
      <button class="btn btn-red" style="width:100%;padding:12px" onclick="doLogin()">Login &rarr;</button>
    </div>

    <div id="registerForm" style="display:none">
      <div class="form-row"><label>Full Name</label><input id="r_name" placeholder="John Doe"></div>
      <div class="form-row"><label>Username</label><input id="r_user" placeholder="username"></div>
      <div class="form-row"><label>Phone (for SMS alerts)</label><input id="r_phone" placeholder="+91XXXXXXXXXX"></div>
      <div class="form-row"><label>Email (for email alerts)</label><input id="r_email" placeholder="you@email.com"></div>
      <div class="form-row"><label>Password</label><input id="r_pass" type="password" placeholder="password"></div>
      <button class="btn btn-green" style="width:100%;padding:12px" onclick="doRegister()">Create Account &rarr;</button>
    </div>
    <div id="msg"></div>
  </div>
</div>

<!-- Main app -->
<div class="layout" id="app" style="display:none">
  <aside class="sidebar">
    <div class="logo">
      <h1>&#x1F6A8; SOS Tracker</h1>
      <small>Emergency Location System</small>
    </div>
    <div class="user-badge" id="userBadge">Loading...</div>

    <!-- GPS status chip -->
    <div class="gps-chip">
      <span class="dot" id="gpsDot"></span>
      <span id="gpsStatus">GPS: initialising...</span>
    </div>

    <nav>
      <a onclick="showPage('dashboard')" id="nav-dashboard">&#x1F4CA; Dashboard</a>
      <a onclick="showPage('sos')"       id="nav-sos">&#x1F198; SOS Alert</a>
      <a onclick="showPage('map')"       id="nav-map">&#x1F5FA; Live Map</a>
      <a onclick="showPage('contacts')"  id="nav-contacts">&#x1F465; Contacts</a>
      <a onclick="showPage('alerts')"    id="nav-alerts">&#x1F514; Alert History</a>
      <a onclick="showPage('geofence')"  id="nav-geofence">&#x1F535; Geofences</a>
      <a onclick="doLogout()" style="margin-top:auto">&#x1F6AA; Logout</a>
    </nav>
  </aside>

  <div class="main">
    <div class="topbar">
      <span id="pageTitle" style="font-weight:700;font-size:1rem">Dashboard</span>
      <span id="coordDisplay" style="font-size:.8rem;color:var(--muted)">Waiting for GPS...</span>
    </div>
    <div class="content" id="content"></div>
  </div>
</div>

<script>
// ── Global state ──────────────────────────────────────────────
let currentUser = null;
let mapObj = null, mapMarker = null, mapPath = null;
let gpsWatchId = null;
let lastKnownLocation = null;   // {latitude, longitude, accuracy, source}
let pollInterval = null;

// ── Auth ─────────────────────────────────────────────────────
function showTab(t) {
  document.getElementById('loginForm').style.display    = t==='login'    ? '' : 'none';
  document.getElementById('registerForm').style.display = t==='register' ? '' : 'none';
  document.getElementById('tab-login').classList.toggle('active', t==='login');
  document.getElementById('tab-register').classList.toggle('active', t==='register');
  hideMsg();
}

function showMsg(text, ok=false) {
  const m = document.getElementById('msg');
  m.textContent = text; m.style.display = 'block';
  m.className = ok ? 'msg-ok' : 'msg-err';
}
function hideMsg() { document.getElementById('msg').style.display = 'none'; }

async function doLogin() {
  const r = await fetch('/login', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({username: document.getElementById('l_user').value,
                          password: document.getElementById('l_pass').value})});
  const d = await r.json();
  if (d.user) { currentUser = d.user; onLogin(); }
  else showMsg(d.error || 'Login failed');
}

async function doRegister() {
  const r = await fetch('/register', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({
      username:  document.getElementById('r_user').value,
      password:  document.getElementById('r_pass').value,
      full_name: document.getElementById('r_name').value,
      phone:     document.getElementById('r_phone').value,
      email:     document.getElementById('r_email').value,
    })});
  const d = await r.json();
  if (d.success) { showMsg('Account created! Please login.', true); showTab('login'); }
  else showMsg(d.error || 'Registration failed');
}

function onLogin() {
  document.getElementById('authOverlay').style.display = 'none';
  document.getElementById('app').style.display        = 'flex';
  document.getElementById('userBadge').textContent    = 'Logged in as: ' + (currentUser.full_name || currentUser.username);
  startBrowserGPS();   // <-- real GPS from device
  startPolling();
  showPage('dashboard');
}

async function doLogout() {
  if (gpsWatchId !== null) navigator.geolocation.clearWatch(gpsWatchId);
  if (pollInterval) clearInterval(pollInterval);
  await fetch('/logout', {method:'POST'});
  location.reload();
}

// ── Real Browser GPS ──────────────────────────────────────────
function startBrowserGPS() {
  if (!navigator.geolocation) {
    setGPSStatus('GPS not supported by browser', false);
    // fall back to IP location on server
    return;
  }

  setGPSStatus('Requesting GPS permission...', false);

  const opts = {
    enableHighAccuracy: true,   // use device GPS chip if available
    maximumAge:         10000,  // accept cached fix up to 10s old
    timeout:            15000,  // wait up to 15s for first fix
  };

  gpsWatchId = navigator.geolocation.watchPosition(
    onGPSSuccess,
    onGPSError,
    opts
  );
}

async function onGPSSuccess(pos) {
  const {latitude, longitude, accuracy, altitude, speed, heading} = pos.coords;
  lastKnownLocation = {latitude, longitude, accuracy, altitude, speed, source: 'browser-gps'};
  setGPSStatus(`GPS active  +/-${accuracy.toFixed(0)}m`, true);
  document.getElementById('coordDisplay').textContent =
    latitude.toFixed(5) + ', ' + longitude.toFixed(5) + '  |  +/-' + accuracy.toFixed(0) + 'm';

  // POST real location to server
  try {
    await fetch('/location/update', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({latitude, longitude, accuracy, altitude, speed})
    });
  } catch(e) { /* ignore network errors */ }

  // Update live map marker
  if (mapObj && mapMarker) {
    mapMarker.setLatLng([latitude, longitude]);
    mapMarker.setPopupContent(`<b>Your live position</b><br>+/-${accuracy.toFixed(0)}m`);
  }
}

function onGPSError(err) {
  const msgs = {1:'GPS permission denied', 2:'GPS position unavailable', 3:'GPS timeout'};
  setGPSStatus((msgs[err.code] || 'GPS error') + ' — using IP location', false);
  document.getElementById('coordDisplay').textContent = 'Using IP-based location';
}

function setGPSStatus(text, active) {
  document.getElementById('gpsStatus').textContent = text;
  document.getElementById('gpsDot').className = 'dot' + (active ? ' active' : '');
}

// ── Pages ─────────────────────────────────────────────────────
function showPage(p) {
  ['dashboard','sos','map','contacts','alerts','geofence'].forEach(id => {
    const el = document.getElementById('nav-'+id);
    if (el) el.classList.toggle('active', id===p);
  });
  document.getElementById('pageTitle').textContent = {
    dashboard:'Dashboard', sos:'SOS Alert', map:'Live Map',
    contacts:'Emergency Contacts', alerts:'Alert History', geofence:'Geofences'
  }[p] || p;
  const c = document.getElementById('content');
  ({dashboard:renderDashboard,sos:renderSOS,map:renderMap,
    contacts:renderContacts,alerts:renderAlerts,geofence:renderGeofence}[p]||function(){})(c);
}

// ── Dashboard ─────────────────────────────────────────────────
async function renderDashboard(c) {
  const s   = await fetch('/status').then(r=>r.json()).catch(()=>({}));
  const loc = s.location || lastKnownLocation || {};
  const alerts = s.active_alerts || [];
  c.innerHTML = `
  <div class="grid4" style="margin-bottom:16px">
    <div class="stat"><div class="val">${alerts.length}</div><div class="lbl">Active Alerts</div></div>
    <div class="stat"><div class="val blue">${loc.latitude ? loc.latitude.toFixed(4) : '--'}</div><div class="lbl">Latitude</div></div>
    <div class="stat"><div class="val blue">${loc.longitude ? loc.longitude.toFixed(4) : '--'}</div><div class="lbl">Longitude</div></div>
    <div class="stat"><div class="val green">${loc.accuracy ? '+/-' + Math.round(loc.accuracy) + 'm' : '--'}</div><div class="lbl">Accuracy</div></div>
  </div>
  <div class="card">
    <h3>Current Location</h3>
    <p style="margin-bottom:8px;color:var(--muted);font-size:.88rem" id="dashAddr">
      ${loc.address || (loc.latitude ? 'Resolving address...' : 'Waiting for GPS fix...')}
    </p>
    <p style="font-size:.8rem;color:var(--muted)">Source: <b style="color:var(--text)">${loc.source || '--'}</b></p>
    ${loc.latitude ? `<a href="https://www.google.com/maps?q=${loc.latitude},${loc.longitude}"
      target="_blank" style="color:var(--red);font-size:.85rem;text-decoration:none">
      View on Google Maps &rarr;</a>` : ''}
  </div>
  <div class="card">
    <h3>Quick SOS</h3>
    <button class="sos-btn" onclick="showPage('sos')">&#x1F198; SEND SOS ALERT</button>
  </div>`;
}

// ── SOS ───────────────────────────────────────────────────────
function renderSOS(c) {
  c.innerHTML = `
  <div class="card">
    <h3>Select Emergency Type</h3>
    <div class="alert-type-grid">
      <button class="type-btn selected" id="t_sos"     onclick="selectType('sos')">
        <span class="icon">&#x1F198;</span>SOS (General)</button>
      <button class="type-btn"          id="t_medical" onclick="selectType('medical')">
        <span class="icon">&#x1F691;</span>Medical</button>
      <button class="type-btn"          id="t_fire"    onclick="selectType('fire')">
        <span class="icon">&#x1F692;</span>Fire</button>
      <button class="type-btn"          id="t_police"  onclick="selectType('police')">
        <span class="icon">&#x1F46E;</span>Police</button>
    </div>
    <div class="form-row">
      <label>Custom Message (optional)</label>
      <textarea id="sosMsg" rows="3" placeholder="Describe your emergency..."></textarea>
    </div>
    <button class="sos-btn" onclick="sendSOS()">&#x1F198; SEND EMERGENCY ALERT</button>
  </div>
  <div id="sosResult"></div>`;
}

let selectedAlertType = 'sos';
function selectType(t) {
  selectedAlertType = t;
  ['sos','medical','fire','police'].forEach(id =>
    document.getElementById('t_'+id).classList.toggle('selected', id===t));
}

async function sendSOS(type, msg) {
  type = type || selectedAlertType;
  msg  = msg  || (document.getElementById('sosMsg') ? document.getElementById('sosMsg').value : '');

  const btn = document.querySelector('.sos-btn');
  if (btn) { btn.disabled = true; btn.textContent = 'Sending...'; }

  const r = await fetch('/sos', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({alert_type: type, message: msg})});
  const d = await r.json();

  if (btn) { btn.disabled = false; btn.innerHTML = '&#x1F198; SEND EMERGENCY ALERT'; }

  const res = document.getElementById('sosResult');
  if (!res) return;
  if (d.alert_id) {
    res.innerHTML = `
    <div class="card" style="border-color:var(--red)">
      <h3 style="color:var(--red)">&#x2705; SOS Alert Sent!</h3>
      <p style="margin-bottom:8px">Alert #<b>${d.alert_id}</b> &bull; Type: <b>${d.alert_type}</b></p>
      <p>SMS sent: <b>${d.sms_sent}</b> &bull; Emails sent: <b>${d.email_sent}</b></p>
      <p style="color:var(--muted);font-size:.82rem;margin-top:8px">
        Location: ${d.latitude.toFixed(5)}, ${d.longitude.toFixed(5)}
        (Source: ${d.source || 'server'})
      </p>
      <p style="font-size:.82rem;margin-top:4px">${d.address || ''}</p>
      <a href="https://www.google.com/maps?q=${d.latitude},${d.longitude}"
         target="_blank" style="color:var(--red);font-size:.85rem">Open Map &rarr;</a>
      <br><br>
      <button class="btn btn-outline" onclick="cancelSOSAlert(${d.alert_id})">Cancel Alert</button>
    </div>`;
  } else {
    res.innerHTML = `<div class="card"><p style="color:#fca5a5">${d.error || 'Failed to send SOS'}</p></div>`;
  }
}

async function cancelSOSAlert(id) {
  const r = await fetch('/sos/'+id+'/cancel', {method:'POST'});
  const d = await r.json();
  alert(d.success ? 'Alert #'+id+' resolved.' : 'Could not cancel alert.');
}

// ── Live Map ──────────────────────────────────────────────────
async function renderMap(c) {
  c.innerHTML = `
  <div class="card">
    <h3>Live Location Map</h3>
    <div id="map"></div>
  </div>`;

  await new Promise(r => setTimeout(r, 80));   // let DOM settle

  const centerLat = lastKnownLocation ? lastKnownLocation.latitude  : 22.5726;
  const centerLon = lastKnownLocation ? lastKnownLocation.longitude : 88.3639;

  mapObj = L.map('map').setView([centerLat, centerLon], 15);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
    {attribution:'&copy; OpenStreetMap contributors'}).addTo(mapObj);

  // User marker
  mapMarker = L.marker([centerLat, centerLon])
    .addTo(mapObj)
    .bindPopup('<b>Your location</b>').openPopup();

  // Draw history path
  const h = await fetch('/location/history?limit=200').then(r=>r.json()).catch(()=>({}));
  if (h.history && h.history.length > 1) {
    const pts = h.history.map(p => [p.latitude, p.longitude]);
    mapPath = L.polyline(pts, {color:'#ff3b3b', weight:3, opacity:.7}).addTo(mapObj);
    // Add start marker
    L.circleMarker(pts[pts.length-1], {radius:6, color:'#22c55e', fillColor:'#22c55e', fillOpacity:1})
      .addTo(mapObj).bindTooltip('Start');
  }

  // If we have real GPS, zoom to it immediately
  if (lastKnownLocation) {
    mapObj.setView([lastKnownLocation.latitude, lastKnownLocation.longitude], 16);
  }
}

// ── Contacts ──────────────────────────────────────────────────
async function renderContacts(c) {
  const d = await fetch('/contacts').then(r=>r.json()).catch(()=>({contacts:[]}));
  const contacts = d.contacts || [];
  const rows = contacts.map(ct => `
    <tr>
      <td>${ct.name}</td>
      <td>${ct.phone}</td>
      <td>${ct.email || '&mdash;'}</td>
      <td>${ct.relation || '&mdash;'}</td>
      <td>${ct.is_primary ? '<span class="badge badge-green">Primary</span>' : ''}</td>
    </tr>`).join('');
  c.innerHTML = `
  <div class="card">
    <h3>Add Emergency Contact</h3>
    <div class="grid2">
      <div class="form-row"><label>Full Name *</label><input id="c_name" placeholder="Jane Doe"></div>
      <div class="form-row"><label>Phone (for SMS alerts) *</label><input id="c_phone" placeholder="+91XXXXXXXXXX"></div>
      <div class="form-row"><label>Email (for email alerts)</label><input id="c_email" placeholder="jane@example.com"></div>
      <div class="form-row"><label>Relation</label><input id="c_rel" placeholder="Mother / Friend / Doctor"></div>
    </div>
    <label style="margin-bottom:12px;display:flex;align-items:center;gap:8px;cursor:pointer">
      <input type="checkbox" id="c_primary" style="width:auto"> Set as primary contact
    </label>
    <button class="btn btn-green" onclick="addContact()">+ Add Contact</button>
    <div id="c_msg" style="margin-top:10px;font-size:.85rem"></div>
  </div>
  <div class="card">
    <h3>Your Contacts (${contacts.length})</h3>
    <table>
      <thead><tr><th>Name</th><th>Phone</th><th>Email</th><th>Relation</th><th>Role</th></tr></thead>
      <tbody>${rows || '<tr><td colspan="5" style="color:var(--muted);text-align:center;padding:20px">No contacts yet. Add one above.</td></tr>'}</tbody>
    </table>
  </div>`;
}

async function addContact() {
  const name  = document.getElementById('c_name').value.trim();
  const phone = document.getElementById('c_phone').value.trim();
  if (!name || !phone) {
    document.getElementById('c_msg').innerHTML = '<span style="color:#fca5a5">Name and phone are required.</span>';
    return;
  }
  const r = await fetch('/contacts', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({name, phone,
      email:      document.getElementById('c_email').value,
      relation:   document.getElementById('c_rel').value,
      is_primary: document.getElementById('c_primary').checked})});
  const d = await r.json();
  if (d.success) { renderContacts(document.getElementById('content')); }
  else document.getElementById('c_msg').innerHTML = '<span style="color:#fca5a5">' + (d.error||'Error') + '</span>';
}

// ── Alerts ────────────────────────────────────────────────────
async function renderAlerts(c) {
  const d = await fetch('/alerts').then(r=>r.json()).catch(()=>({alerts:[]}));
  const alerts = d.alerts || [];
  const statusClass = {active:'badge-red', resolved:'badge-green', cancelled:'badge-yellow'};
  const rows = alerts.map(a => `
    <tr>
      <td>#${a.id}</td>
      <td><span class="badge ${statusClass[a.status]||'badge-yellow'}">${a.status}</span></td>
      <td>${a.alert_type}</td>
      <td>${(+a.latitude).toFixed(5)}, ${(+a.longitude).toFixed(5)}</td>
      <td style="font-size:.75rem;color:var(--muted)">${String(a.created_at).slice(0,19)}</td>
      <td>
        <a href="https://www.google.com/maps?q=${a.latitude},${a.longitude}"
           target="_blank" style="color:var(--red);font-size:.8rem">Map</a>
        ${a.status==='active' ? `&nbsp;<button class="btn btn-outline" style="padding:3px 10px;font-size:.78rem"
          onclick="cancelSOSAlert(${a.id})">Cancel</button>` : ''}
      </td>
    </tr>`).join('');
  c.innerHTML = `
  <div class="card">
    <h3>Alert History (${alerts.length})</h3>
    <table>
      <thead><tr><th>ID</th><th>Status</th><th>Type</th><th>Coordinates</th><th>Time</th><th>Action</th></tr></thead>
      <tbody>${rows || '<tr><td colspan="6" style="color:var(--muted);text-align:center;padding:20px">No alerts yet.</td></tr>'}</tbody>
    </table>
  </div>`;
}

// ── Geofences ─────────────────────────────────────────────────
async function renderGeofence(c) {
  const d = await fetch('/geofence').then(r=>r.json()).catch(()=>({geofences:[]}));
  const fences = d.geofences || [];
  const rows = fences.map(g => `
    <tr>
      <td>${g.name}</td>
      <td>${(+g.latitude).toFixed(5)}</td>
      <td>${(+g.longitude).toFixed(5)}</td>
      <td>${g.radius} m</td>
    </tr>`).join('');
  c.innerHTML = `
  <div class="card">
    <h3>Add Safe Zone (Geofence)</h3>
    <div class="grid2">
      <div class="form-row"><label>Zone Name</label><input id="g_name" placeholder="Home / Office / School"></div>
      <div class="form-row"><label>Radius (metres)</label><input id="g_rad" type="number" value="500"></div>
      <div class="form-row"><label>Latitude</label><input id="g_lat" placeholder="22.5726"></div>
      <div class="form-row"><label>Longitude</label><input id="g_lon" placeholder="88.3639"></div>
    </div>
    <div style="display:flex;gap:10px">
      <button class="btn btn-green" onclick="addGeo()">+ Add Geofence</button>
      <button class="btn btn-blue"  onclick="useMyLocation()">Use My GPS Location</button>
    </div>
    <div id="g_msg" style="margin-top:10px;font-size:.85rem"></div>
  </div>
  <div class="card">
    <h3>Active Geofences (${fences.length})</h3>
    <table>
      <thead><tr><th>Name</th><th>Latitude</th><th>Longitude</th><th>Radius</th></tr></thead>
      <tbody>${rows || '<tr><td colspan="4" style="color:var(--muted);text-align:center;padding:20px">No geofences yet.</td></tr>'}</tbody>
    </table>
  </div>`;
}

function useMyLocation() {
  if (lastKnownLocation) {
    document.getElementById('g_lat').value = lastKnownLocation.latitude.toFixed(6);
    document.getElementById('g_lon').value = lastKnownLocation.longitude.toFixed(6);
    document.getElementById('g_msg').innerHTML = '<span style="color:#4ade80">GPS location filled in.</span>';
  } else {
    document.getElementById('g_msg').innerHTML = '<span style="color:#fca5a5">GPS not ready yet. Wait a moment and try again.</span>';
  }
}

async function addGeo() {
  const name = document.getElementById('g_name').value.trim();
  const lat  = parseFloat(document.getElementById('g_lat').value);
  const lon  = parseFloat(document.getElementById('g_lon').value);
  const rad  = parseFloat(document.getElementById('g_rad').value);
  if (!name || isNaN(lat) || isNaN(lon)) {
    document.getElementById('g_msg').innerHTML = '<span style="color:#fca5a5">Name, latitude, and longitude are required.</span>';
    return;
  }
  const r = await fetch('/geofence', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({name, latitude:lat, longitude:lon, radius:rad})});
  const d = await r.json();
  if (d.success) renderGeofence(document.getElementById('content'));
  else document.getElementById('g_msg').innerHTML = '<span style="color:#fca5a5">' + (d.error||'Error') + '</span>';
}

// ── Polling ───────────────────────────────────────────────────
function startPolling() {
  pollInterval = setInterval(async () => {
    const s = await fetch('/status').then(r=>r.json()).catch(()=>null);
    if (!s) return;
    if (s.location) {
      const loc = s.location;
      // only update lastKnownLocation from server if we have no browser GPS
      if (!lastKnownLocation || lastKnownLocation.source !== 'browser-gps') {
        lastKnownLocation = loc;
        const cd = document.getElementById('coordDisplay');
        if (cd) cd.textContent = (loc.latitude||'').toString().slice(0,9) + ', ' +
                                 (loc.longitude||'').toString().slice(0,9) + '  |  ' + (loc.source||'');
      }
      // update map marker from server if map is open
      if (mapObj && mapMarker && loc.latitude) {
        mapMarker.setLatLng([loc.latitude, loc.longitude]);
      }
    }
  }, 6000);
}
</script>
</body>
</html>
"""


# ─────────────────────────────────────────────────────────────
# API Routes
# ─────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template_string(DASHBOARD_HTML)


# ── Auth ──────────────────────────────────────────────────────

@app.route("/register", methods=["POST"])
def register():
    d  = request.get_json() or {}
    ok, msg = create_user(
        d.get("username",""), d.get("password",""),
        d.get("full_name",""), d.get("phone",""), d.get("email","")
    )
    return jsonify({"success": ok, "message": msg} if ok else {"error": msg})


@app.route("/login", methods=["POST"])
def login():
    d    = request.get_json() or {}
    user = authenticate_user(d.get("username",""), d.get("password",""))
    if user:
        session["user_id"]   = user["id"]
        session["user_name"] = user.get("full_name") or user.get("username","")
        return jsonify({"user": user})
    return jsonify({"error": "Invalid username or password"}), 401


@app.route("/logout", methods=["POST"])
def logout():
    uid = session.pop("user_id", None)
    if uid:
        stop_tracking(uid)
    session.clear()
    return jsonify({"ok": True})


# ── Real location update from browser GPS ─────────────────────

@app.route("/location/update", methods=["POST"])
@login_required
def api_location_update():
    """
    Called by the browser whenever navigator.geolocation fires.
    Saves the real GPS fix to DB and updates the in-memory tracker cache.
    """
    d   = request.get_json() or {}
    uid = session["user_id"]
    lat = d.get("latitude")
    lon = d.get("longitude")
    if lat is None or lon is None:
        return jsonify({"error": "latitude and longitude required"}), 400

    # Resolve address asynchronously (best-effort)
    address = ""
    try:
        address = get_address(lat, lon)
    except Exception:
        pass

    # Save to DB
    save_location(
        uid, lat, lon,
        altitude = d.get("altitude"),
        accuracy = d.get("accuracy"),
        speed    = d.get("speed"),
        address  = address,
    )

    # Push into in-memory tracker so SOS picks it up instantly
    tracker = _trackers.get(uid)
    if tracker:
        import datetime
        tracker.current = {
            "latitude":  lat,
            "longitude": lon,
            "altitude":  d.get("altitude"),
            "accuracy":  d.get("accuracy"),
            "speed":     d.get("speed"),
            "address":   address,
            "source":    "browser-gps",
            "timestamp": datetime.datetime.now().isoformat(),
        }

    # Check geofences
    try:
        breaches = check_geofence_breaches(uid, lat, lon)
        if breaches:
            from sos_engine import _on_geofence_breach
            _on_geofence_breach(uid, breaches, {"latitude": lat, "longitude": lon})
    except Exception:
        pass

    return jsonify({"ok": True, "address": address})


# ── Tracking lifecycle ────────────────────────────────────────

@app.route("/tracking/start", methods=["POST"])
@login_required
def api_start_tracking():
    """
    Starts an IP-based background tracker as a fallback.
    The primary source is now browser GPS via /location/update.
    """
    uid = session["user_id"]
    start_tracking(uid, use_simulation=False)   # real IP, not simulation
    return jsonify({"tracking": True})


@app.route("/tracking/stop", methods=["POST"])
@login_required
def api_stop_tracking():
    stop_tracking(session["user_id"])
    return jsonify({"tracking": False})


# ── Status & location ─────────────────────────────────────────

@app.route("/status")
@login_required
def api_status():
    return jsonify(get_user_status(session["user_id"]))


@app.route("/location")
@login_required
def api_location():
    status = get_user_status(session["user_id"])
    return jsonify({"location": status.get("location")})


@app.route("/location/history")
@login_required
def api_location_history():
    limit   = int(request.args.get("limit", 100))
    history = get_location_history(session["user_id"], limit)
    return jsonify({"history": history})


# ── SOS ───────────────────────────────────────────────────────

@app.route("/sos", methods=["POST"])
@login_required
def api_trigger_sos():
    d      = request.get_json() or {}
    result = trigger_sos(
        user_id    = session["user_id"],
        user_name  = session.get("user_name", "User"),
        alert_type = d.get("alert_type", "sos"),
        message    = d.get("message", ""),
    )
    return jsonify(result)


@app.route("/sos/<int:alert_id>/cancel", methods=["POST"])
@login_required
def api_cancel_sos(alert_id):
    ok = cancel_sos(alert_id)
    return jsonify({"success": ok})


@app.route("/alerts")
@login_required
def api_alerts():
    alerts = get_all_user_alerts(session["user_id"])
    return jsonify({"alerts": alerts})


# ── Contacts ──────────────────────────────────────────────────

@app.route("/contacts", methods=["GET", "POST"])
@login_required
def api_contacts():
    uid = session["user_id"]
    if request.method == "POST":
        d = request.get_json() or {}
        if not d.get("name") or not d.get("phone"):
            return jsonify({"error": "name and phone are required"}), 400
        add_emergency_contact(
            uid, d["name"], d["phone"],
            d.get("email",""), d.get("relation",""),
            d.get("is_primary", False)
        )
        return jsonify({"success": True})
    return jsonify({"contacts": get_emergency_contacts(uid)})


# ── Geofences ─────────────────────────────────────────────────

@app.route("/geofence", methods=["GET", "POST"])
@login_required
def api_geofence():
    uid = session["user_id"]
    if request.method == "POST":
        d = request.get_json() or {}
        if not d.get("name"):
            return jsonify({"error": "name is required"}), 400
        gid = add_geofence(
            uid, d["name"],
            d.get("latitude", 0), d.get("longitude", 0),
            d.get("radius", 500)
        )
        return jsonify({"success": True, "geofence_id": gid})
    return jsonify({"geofences": get_geofences(uid)})


# ─────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    init_db()
    print("""
+--------------------------------------------------+
|  SOS Emergency Location Tracker  v2             |
|  Dashboard -> http://127.0.0.1:5000              |
|  GPS: Real browser GPS + IP fallback             |
+--------------------------------------------------+
""")
    app.run(host=FLASK_HOST, port=FLASK_PORT, debug=FLASK_DEBUG)
