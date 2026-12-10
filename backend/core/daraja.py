"""Minimal Safaricom Daraja client: OAuth, C2B register-URL and (sandbox only) C2B simulate."""
import base64
from datetime import datetime
from zoneinfo import ZoneInfo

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


def stk_push(phone, amount, account_reference, description, callback_url):
    """Prompt a customer to authorize an M-Pesa payment for a subscription."""
    shortcode, passkey = settings.MPESA_SHORTCODE, settings.MPESA_PASSKEY
    if not shortcode or not passkey:
        raise DarajaError("MPESA_SHORTCODE and MPESA_PASSKEY must be configured for online payments.")
    timestamp = datetime.now(ZoneInfo(settings.TIME_ZONE)).strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(f"{shortcode}{passkey}{timestamp}".encode()).decode()
    body = {
        "BusinessShortCode": shortcode,
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": settings.MPESA_TRANSACTION_TYPE,
        "Amount": int(amount),
        "PartyA": phone,
        "PartyB": shortcode,
        "PhoneNumber": phone,
        "CallBackURL": callback_url,
        "AccountReference": account_reference,
        "TransactionDesc": description[:13],
    }
    return _post("/mpesa/stkpush/v1/processrequest", body)
