"""Minimal Safaricom Daraja client: OAuth, C2B register-URL, (sandbox) simulate, and M-Pesa Express (STK push)."""
import base64
from datetime import datetime

from django.conf import settings


class DarajaError(Exception):
    pass


def _base():
    return "https://api.safaricom.co.ke" if settings.MPESA_ENV == "production" else "https://sandbox.safaricom.co.ke"


def _requests():
    try:
        import requests
        return requests
    except ImportError:
        raise DarajaError("The 'requests' package is missing. Run: pip install requests")


def _token(key=None, secret=None):
    rq = _requests()
    try:
        r = rq.get(f"{_base()}/oauth/v1/generate", params={"grant_type": "client_credentials"},
                   auth=(key or settings.MPESA_CONSUMER_KEY, secret or settings.MPESA_CONSUMER_SECRET), timeout=30)
    except rq.RequestException as e:
        raise DarajaError(f"Could not reach Safaricom: {e}")
    if r.status_code != 200:
        raise DarajaError("Safaricom rejected the Consumer Key / Secret. Check MPESA_CONSUMER_KEY and MPESA_CONSUMER_SECRET in backend/.env (or the landlord's own keys).")
    return r.json()["access_token"]


def _post(path, body, key=None, secret=None):
    rq = _requests()
    token = _token(key, secret)
    try:
        r = rq.post(_base() + path, json=body, headers={"Authorization": f"Bearer {token}"}, timeout=30)
    except rq.RequestException as e:
        raise DarajaError(f"Could not reach Safaricom: {e}")
    try:
        data = r.json()
    except ValueError:
        data = {"errorMessage": r.text[:200]}
    if r.status_code >= 400:
        raise DarajaError(data.get("errorMessage") or data.get("ResponseDescription") or str(data))
    return data


def register_urls(shortcode, confirmation_url, validation_url):
    return _post("/mpesa/c2b/v1/registerurl", {"ShortCode": shortcode, "ResponseType": "Completed",
                                               "ConfirmationURL": confirmation_url, "ValidationURL": validation_url})


def simulate(shortcode, amount, ref, msisdn):
    return _post("/mpesa/c2b/v1/simulate", {"ShortCode": shortcode, "CommandID": "CustomerPayBillOnline",
                                            "Amount": int(amount), "Msisdn": msisdn, "BillRefNumber": ref})


def stk_push(phone, amount, reference, description, callback_url, shortcode=None, passkey=None, kind=None, key=None, secret=None, party_b=None):
    """M-Pesa Express: a payment prompt pops up on the customer's phone.
    kind="till" pays a Till number (Buy Goods): shortcode is then the store / head-office number and party_b the Till number. kind="paybill" pays a PayBill. Defaults come from .env (used for subscriptions)."""
    code = shortcode or settings.MPESA_SHORTCODE
    pk = passkey or settings.MPESA_PASSKEY
    ttype = {"till": "CustomerBuyGoodsOnline", "paybill": "CustomerPayBillOnline"}.get(kind) or getattr(settings, "MPESA_TRANSACTION_TYPE", "CustomerPayBillOnline")
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(f"{code}{pk}{ts}".encode()).decode()
    return _post("/mpesa/stkpush/v1/processrequest", {
        "BusinessShortCode": code, "Password": password, "Timestamp": ts, "TransactionType": ttype,
        "Amount": int(amount), "PartyA": phone, "PartyB": party_b or code, "PhoneNumber": phone,
        "CallBackURL": callback_url, "AccountReference": reference[:12], "TransactionDesc": description[:13]}, key, secret)