"""Optional SMS through Africa's Talking. It does nothing unless AT_USERNAME and AT_API_KEY are set in backend/.env."""
import logging
import re

from django.conf import settings


def enabled():
    return bool(getattr(settings, "AT_USERNAME", "") and getattr(settings, "AT_API_KEY", ""))


def to_e164(raw):
    d = re.sub(r"\D", "", raw or "")
    if len(d) == 10 and d.startswith("0"): d = "254" + d[1:]
    elif len(d) == 9 and d[0] in "71": d = "254" + d
    return "+" + d if len(d) == 12 and d.startswith("254") else ""


def send_sms(phone, message):
    """Returns True if Africa's Talking accepted the message."""
    to = to_e164(phone)
    if not (enabled() and to):
        return False
    try:
        import requests
        base = "https://api.sandbox.africastalking.com" if settings.AT_USERNAME == "sandbox" else "https://api.africastalking.com"
        data = {"username": settings.AT_USERNAME, "to": to, "message": message[:300]}
        if getattr(settings, "AT_SENDER", ""): data["from"] = settings.AT_SENDER
        r = requests.post(f"{base}/version1/messaging", data=data, headers={"apiKey": settings.AT_API_KEY, "Accept": "application/json"}, timeout=20)
        return r.status_code in (200, 201)
    except Exception:
        logging.getLogger(__name__).exception("SMS to %s failed", to)
        return False