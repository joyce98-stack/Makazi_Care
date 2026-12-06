"""Minimal Safaricom Daraja client: OAuth, C2B register-URL and (sandbox only) C2B simulate."""
from django.conf import settings

import requests


class DarajaError(Exception):
    pass


def _base():
    return "https://api.safaricom.co.ke" if settings.MPESA_ENV == "production" else "https://sandbox.safaricom.co.ke"


def _token():
    try:
        r = requests.get(f"{_base()}/oauth/v1/generate", params={"grant_type": "client_credentials"},
                         auth=(settings.MPESA_CONSUMER_KEY, settings.MPESA_CONSUMER_SECRET), timeout=30)
    except requests.RequestException as e:
        raise DarajaError(f"Could not reach Safaricom: {e}")
    if r.status_code != 200:
        raise DarajaError("Safaricom rejected your Consumer Key / Secret. Check MPESA_CONSUMER_KEY and MPESA_CONSUMER_SECRET in backend/.env.")
    return r.json()["access_token"]


def _post(path, body):
    token = _token()
    try:
        r = requests.post(_base() + path, json=body, headers={"Authorization": f"Bearer {token}"}, timeout=30)
    except requests.RequestException as e:
        raise DarajaError(f"Could not reach Safaricom: {e}")
    try:
        data = r.json()
    except ValueError:
        data = {"errorMessage": r.text[:200]}
    if r.status_code >= 400:
        raise DarajaError(data.get("errorMessage") or data.get("ResponseDescription") or str(data))
    return data


def register_urls(shortcode, confirmation_url, validation_url):
    """Tell Safaricom where to send payment notifications for this PayBill."""
    return _post("/mpesa/c2b/v1/registerurl", {"ShortCode": shortcode, "ResponseType": "Completed",
                                               "ConfirmationURL": confirmation_url, "ValidationURL": validation_url})


def simulate(shortcode, amount, ref, msisdn):
    """Sandbox only: pretend a customer paid the PayBill."""
    return _post("/mpesa/c2b/v1/simulate", {"ShortCode": shortcode, "CommandID": "CustomerPayBillOnline",
                                            "Amount": int(amount), "Msisdn": msisdn, "BillRefNumber": ref})
