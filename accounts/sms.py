"""Send a one-time code by SMS.

Local / demo: the code is printed to the server console (no provider, no cost).
Production: set SMS_PROVIDER, SMS_URL and SMS_API_KEY in the environment and the
same send() call goes out through the real provider (Kavenegar, Twilio, …).
"""
import json
import sys
import urllib.request

from django.conf import settings


def _log(text):
    """Print without dying on a non-UTF-8 Windows console codepage."""
    try:
        print(text)
    except UnicodeEncodeError:
        try:
            sys.stdout.buffer.write(text.encode("utf-8", "replace") + b"\n")
            sys.stdout.flush()
        except Exception:  # noqa: BLE001
            pass


def send(phone, text):
    provider = getattr(settings, "SMS_PROVIDER", "console")
    url = getattr(settings, "SMS_URL", "")
    key = getattr(settings, "SMS_API_KEY", "")
    if provider == "console" or not url or not key:
        # No provider configured: keep the code visible for local testing.
        _log(f"[SMS -> {phone}] {text}")
        return True
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps({"receptor": phone, "message": text, "apikey": key}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=12)
        return True
    except Exception as exc:  # noqa: BLE001
        _log(f"SMS send failed: {exc}")
        return False
