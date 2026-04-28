"""
=============================================================
  SOS & Emergency System - Alert / Notification Module
=============================================================
  Handles: SMS (Twilio), Email (SMTP), Console fallback
=============================================================
"""

import smtplib
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text       import MIMEText
from datetime              import datetime

from config   import (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN,
                      TWILIO_PHONE_NUMBER, SMTP_HOST, SMTP_PORT,
                      SMTP_USER, SMTP_PASSWORD)
from database import get_emergency_contacts
from location_tracker import get_google_maps_url

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# SMS via Twilio
# ─────────────────────────────────────────────────────────────

def send_sms(to_phone: str, message: str) -> bool:
    """Send SMS using Twilio.  Returns True on success."""
    try:
        from twilio.rest import Client          # pip install twilio
        client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        client.messages.create(
            body  = message,
            from_ = TWILIO_PHONE_NUMBER,
            to    = to_phone,
        )
        logger.info("SMS sent to %s", to_phone)
        return True
    except ImportError:
        logger.warning("Twilio not installed – SMS printed to console.")
        _console_fallback("SMS", to_phone, message)
        return False
    except Exception as exc:
        logger.error("SMS failed to %s: %s", to_phone, exc)
        return False


# ─────────────────────────────────────────────────────────────
# Email via SMTP
# ─────────────────────────────────────────────────────────────

def send_email(to_email: str, subject: str, body: str,
               html_body: str = "") -> bool:
    """Send email using configured SMTP server.  Returns True on success."""
    try:
        msg                   = MIMEMultipart("alternative")
        msg["Subject"]        = subject
        msg["From"]           = SMTP_USER
        msg["To"]             = to_email
        msg.attach(MIMEText(body, "plain"))
        if html_body:
            msg.attach(MIMEText(html_body, "html"))

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(SMTP_USER, to_email, msg.as_string())
        logger.info("Email sent to %s", to_email)
        return True
    except Exception as exc:
        logger.error("Email failed to %s: %s", to_email, exc)
        _console_fallback("EMAIL", to_email, body)
        return False


# ─────────────────────────────────────────────────────────────
# Console fallback (always works – useful for testing)
# ─────────────────────────────────────────────────────────────

def _console_fallback(method: str, recipient: str, message: str):
    border = "=" * 60
    # Strip non-ASCII so we never crash on Windows cp1252 console
    safe_msg = message.encode("ascii", errors="replace").decode("ascii")
    print(f"\n{border}")
    print(f"  [{method} ALERT - {datetime.now():%Y-%m-%d %H:%M:%S}]")
    print(f"  To      : {recipient}")
    print(f"  Message : {safe_msg[:300]}")
    print(f"{border}\n")


# ─────────────────────────────────────────────────────────────
# High-level SOS dispatcher
# ─────────────────────────────────────────────────────────────

class AlertManager:

    @staticmethod
    def _build_sos_message(user_name: str, lat: float, lon: float,
                           alert_type: str, custom_msg: str) -> tuple:
        """Build ASCII-safe plain-text + HTML alert messages."""
        maps_url   = get_google_maps_url(lat, lon)
        timestamp  = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        type_upper = alert_type.upper()

        plain = (
            f"[!] {type_upper} ALERT!\n"
            f"User      : {user_name}\n"
            f"Time      : {timestamp}\n"
            f"Location  : {lat:.6f}, {lon:.6f}\n"
            f"Map       : {maps_url}\n"
        )
        if custom_msg:
            plain += f"Message   : {custom_msg}\n"
        plain += "\nPlease respond immediately or contact emergency services."

        html = f"""
<html><body style="font-family:Arial,sans-serif;padding:20px">
  <div style="background:#ff4444;color:#fff;padding:15px;border-radius:8px">
    <h2>[!] {type_upper} ALERT</h2>
  </div>
  <table style="margin-top:15px;width:100%">
    <tr><td><b>User</b></td><td>{user_name}</td></tr>
    <tr><td><b>Time</b></td><td>{timestamp}</td></tr>
    <tr><td><b>Coordinates</b></td><td>{lat:.6f}, {lon:.6f}</td></tr>
    {"<tr><td><b>Message</b></td><td>" + custom_msg + "</td></tr>" if custom_msg else ""}
  </table>
  <a href="{maps_url}"
     style="display:inline-block;margin-top:15px;padding:10px 20px;
            background:#ff4444;color:#fff;border-radius:6px;text-decoration:none">
    View on Google Maps
  </a>
  <p style="color:#888;margin-top:20px">Please respond immediately or contact emergency services.</p>
</body></html>
"""
        return plain, html

    @classmethod
    def send_sos_to_all_contacts(cls, user_id: int, user_name: str,
                                  lat: float, lon: float,
                                  alert_type: str = "sos",
                                  custom_msg: str = "") -> dict:
        """
        Notify every emergency contact via SMS and email.
        Returns summary dict {'sms_sent': N, 'email_sent': N, 'failed': N}.
        """
        contacts = get_emergency_contacts(user_id)
        if not contacts:
            logger.warning("No emergency contacts for user_id=%s", user_id)
            _console_fallback(
                "SOS", "NO CONTACTS",
                f"SOS from {user_name} at {lat:.6f},{lon:.6f}"
            )
            return {"sms_sent": 0, "email_sent": 0, "failed": 0}

        plain, html = cls._build_sos_message(user_name, lat, lon, alert_type, custom_msg)
        summary     = {"sms_sent": 0, "email_sent": 0, "failed": 0}

        for c in contacts:
            subject = f"[!] {alert_type.upper()} ALERT - {user_name} needs help!"
            if c.get("phone"):
                ok = send_sms(c["phone"], plain)
                if ok:
                    summary["sms_sent"]  += 1
                else:
                    summary["failed"] += 1
            if c.get("email"):
                ok = send_email(c["email"], subject, plain, html)
                if ok:
                    summary["email_sent"] += 1
                else:
                    summary["failed"] += 1

        logger.info("SOS dispatch complete: %s", summary)
        return summary

    @classmethod
    def send_geofence_alert(cls, user_id: int, user_name: str,
                             lat: float, lon: float, fence_name: str,
                             distance: float):
        contacts = get_emergency_contacts(user_id)
        msg = (
            f"[!] GEOFENCE BREACH\n"
            f"User {user_name} has left the safe zone '{fence_name}'.\n"
            f"Distance from zone: {distance:.0f} m\n"
            f"Location: {lat:.6f}, {lon:.6f}\n"
            f"Map: {get_google_maps_url(lat, lon)}"
        )
        subject = f"[!] Geofence Breach - {user_name}"
        for c in contacts:
            if c.get("phone"):
                send_sms(c["phone"], msg)
            if c.get("email"):
                send_email(c["email"], subject, msg)

