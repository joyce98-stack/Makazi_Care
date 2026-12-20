import calendar
import logging
import math
import re
import smtplib
import socket
import base64
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib.auth import authenticate
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F, Q, Sum
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from . import daraja, reminders
from .models import *

STAFF = ("landlord", "manager", "admin")


class Bad(APIException):
    status_code = 400


class Expired(APIException):
    status_code = 402


def need(u, *roles):
    if u.role not in roles:
        raise PermissionDenied("You do not have access to this.")


def num(v, label="amount"):
    try:
        n = Decimal(str(v))
    except (InvalidOperation, TypeError):
        raise Bad(f"Invalid {label}.")
    if n < 0:
        raise Bad(f"Invalid {label}.")
    return n


def day(s, label="date"):
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        raise Bad(f"Invalid {label}.")


def props_for(u):
    if u.role == "admin": return Property.objects.all()
    if u.role == "landlord": return Property.objects.filter(owner=u)
    if u.role == "manager": return Property.objects.filter(managers=u)
    return Property.objects.filter(units__tenants__user=u).distinct()


def tenants_for(u):
    if u.role == "tenant": return Tenant.objects.filter(user=u)
    return Tenant.objects.filter(unit__property__in=props_for(u)).select_related("user", "unit__property")


def udict(u):
    return {"id": u.id, "name": u.name, "email": u.email, "phone": u.phone, "role": u.role, "must_change_password": u.must_change_password}


def tok(u):
    return Token.objects.get_or_create(user=u)[0].key


def session(u):
    return {"token": tok(u), "user": udict(u)}


# ------------------------------------------------------------------ auth
def make_user(d, role, minlen=12, **extra):
    email, pw = (d.get("email") or "").strip().lower(), d.get("password") or ""
    if not (d.get("name") or "").strip() or not email: raise Bad("Name and email are required.")
    if len(pw) < minlen: raise Bad(f"Password must be at least {minlen} characters.")
    if d.get("passwordConfirm") is not None and pw != d["passwordConfirm"]: raise Bad("Passwords do not match.")
    if User.objects.filter(email=email).exists(): raise Bad("An account with this email already exists.")
    return User.objects.create_user(email, pw, name=d["name"].strip(), role=role, phone=d.get("phone", ""), **extra)


@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
def login(request):
    d = request.data
    email, pw = (d.get("email") or "").strip().lower(), d.get("password") or ""
    labels = {"landlord": "Landlord", "manager": "Property manager", "tenant": "Tenant", "admin": "System admin"}
    account = User.objects.filter(email__iexact=email).first()
    u = authenticate(request, username=account.email, password=pw) if account else None
    if not u:
        if account and not account.is_active and account.check_password(pw):
            raise Bad("This account has been switched off. Please contact your landlord or property manager.")
        raise Bad("Invalid email or password. Check both, or ask your landlord or administrator to reset your password.")
    if d.get("role") and u.role != d["role"]:                          # the password was right, so it is safe to say which portal
        raise Bad(f"This is a {labels.get(u.role, u.role)} account. Choose the \u201c{labels.get(u.role, u.role)}\u201d portal and sign in again.")
    return Response(session(u))


@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
def register_landlord(request):
    return Response(session(make_user(request.data, "landlord")), status=201)


@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
def register_manager(request):
    d = request.data
    if not (d.get("bio") or "").strip(): raise Bad("Please write a few words about yourself.")
    u = make_user(d, "manager", headline=d.get("headline", "")[:100], bio=d.get("bio", "")[:1000],
                  experience_years=int(d.get("experienceYears") or 0), service_areas=d.get("serviceAreas", "")[:200],
                  skills=d.get("skills", []), property_types=d.get("propertyTypes", []), listed=bool(d.get("listed")))
    return Response(session(u), status=201)


@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
def register_admin(request):
    """Public page: an existing admin's credentials authorise creating another admin."""
    d = request.data
    a = authenticate(request, username=(d.get("currentAdminEmail") or "").strip().lower(), password=d.get("currentAdminPassword") or "")
    if not a or a.role != "admin": raise Bad("Admin verification failed.")
    make_user(d, "admin", is_staff=True)
    return Response({"detail": "Administrator created."}, status=201)


@api_view(["POST"])
def create_admin(request):
    need(request.user, "admin")
    make_user(request.data, "admin", is_staff=True)
    return Response({"detail": "Administrator created."}, status=201)


@api_view(["GET"])
def me(request):
    return Response(udict(request.user))


@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
def forgot(request):
    u = User.objects.filter(email__iexact=(request.data.get("email") or "").strip()).first()
    if not real_email():
        if u:                                              # development: the link prints in the Django terminal
            link = f"{settings.FRONTEND_URL}/password-reset.html?uid={urlsafe_base64_encode(force_bytes(u.pk))}&token={default_token_generator.make_token(u)}"
            send_mail("Reset your Makazi Care password", f"Reset link: {link}", None, [u.email])
        raise Bad("Email is not set up on this server yet, so a reset link cannot be sent. Please ask your landlord or administrator to reset your password for you.")
    if u:
        link = f"{settings.FRONTEND_URL}/password-reset.html?uid={urlsafe_base64_encode(force_bytes(u.pk))}&token={default_token_generator.make_token(u)}"
        ok, reason = try_send("Reset your Makazi Care password", f"Hello {u.name},\n\nReset your password (link valid for one hour, single use):\n{link}\n\nIf you did not ask for this, ignore this email.", u.email)
        if not ok:
            raise Bad("We could not send the reset email right now. Please try again later, or ask your landlord or administrator to reset your password for you.")
    return Response({"detail": "If the account exists, a reset link has been sent. Check your inbox and spam folder."})


@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
def reset(request):
    d = request.data
    try:
        u = User.objects.get(pk=urlsafe_base64_decode(d.get("uid", "")).decode())
    except Exception:
        raise Bad("This reset link is invalid.")
    if not default_token_generator.check_token(u, d.get("token", "")): raise Bad("This reset link is invalid or has expired.")
    if len(d.get("password", "")) < 12 or d.get("password") != d.get("confirmPassword"): raise Bad("Passwords must match and be at least 12 characters.")
    u.set_password(d["password"]); u.save()
    Token.objects.filter(user=u).delete()
    return Response({"detail": "Password updated."})


# ------------------------------------------------------------------ properties / tenants
def prop_dict(p):
    units = list(p.units.all())
    occ = sum(1 for x in units if x.tenants.all())
    types = {}
    for x in units:
        t = types.setdefault((x.house_type, float(x.rent)), {"type": x.house_type, "price": float(x.rent), "count": 0})
        t["count"] += 1
    return {"id": p.id, "name": p.name, "location": p.location, "category": p.category, "photo": p.photo,
            "units": len(units), "occupied": occ, "vacant": len(units) - occ, "types": list(types.values()),
            "managers": [m.name for m in p.managers.all()],
            "unit_list": [{"id": x.id, "name": x.name, "type": x.house_type, "rent": float(x.rent), "vacant": not x.tenants.all()} for x in units]}


def property_qs(u):
    return props_for(u).prefetch_related("units__tenants", "managers")


@api_view(["GET", "POST"])
def properties(request):
    u = request.user
    if request.method == "POST":
        need(u, "landlord")
        ensure_active(u)
        d = request.data
        if not (d.get("name") or "").strip() or not (d.get("location") or "").strip(): raise Bad("Name and location are required.")
        types = [t for t in d.get("types", []) if t.get("type")]
        if not types: raise Bad("Add at least one house type.")
        check_capacity(u, sum(int(t.get("count") or 0) for t in types))
        plan = []                                           # (house type, rent, unit name or None) for every unit to create
        for t in types:
            count, price = int(t.get("count") or 0), num(t.get("price"), "price")
            if not 1 <= count <= 500: raise Bad("Counts must be between 1 and 500.")
            names = [x.strip()[:60] for x in str(t.get("names") or "").replace("\n", ",").split(",") if x.strip()][:count]
            plan += [(t["type"], price, names[i] if i < len(names) else None) for i in range(count)]
        custom = [nm.lower() for _, _, nm in plan if nm]
        if len(custom) != len(set(custom)): raise Bad("Two units have the same name. Each unit needs its own name.")
        with transaction.atomic():
            p = Property.objects.create(owner=u, name=d["name"].strip(), location=d["location"].strip(),
                                        category=d.get("category", "apartment"), photo=save_photo(d.get("photo")))
            taken, k, base = set(custom), 0, ("H" if p.category == "house" else "U")
            for typ, price, nm in plan:
                if not nm:                                  # no name given: U1, U2, ... skipping any name already used
                    k += 1
                    while f"{base}{k}".lower() in taken: k += 1
                    nm = f"{base}{k}"; taken.add(nm.lower())
                Unit.objects.create(property=p, house_type=typ, rent=price, name=nm)
        audit(u, "Added property", p.name)
        return Response(prop_dict(property_qs(u).get(pk=p.pk)), status=201)
    return Response([prop_dict(p) for p in property_qs(u)])


def tenant_dict(t):
    unit = t.unit
    return {"id": t.id, "user_id": t.user_id, "name": t.user.name, "email": t.user.email, "phone": t.user.phone,
            "unit": unit.name if unit else "", "property": unit.property.name if unit else "", "property_id": unit.property_id if unit else None,
            "rent": float(unit.rent) if unit else 0, "since": t.move_in.isoformat(), "ref": t.payment_ref,
            "status": "overdue" if any(c.overdue for c in t.charges.all()) else "paid", "pending": t.user.must_change_password}


@api_view(["GET"])
def tenants(request):
    need(request.user, *STAFF)
    rows = [tenant_dict(t) for t in tenants_for(request.user).prefetch_related("charges")]
    owed = sum(c.outstanding for t in tenants_for(request.user) for c in t.charges.all() if c.overdue)
    return Response({"tenants": rows, "rent_roll": sum(r["rent"] for r in rows), "outstanding": float(owed),
                     "overdue_units": sum(1 for r in rows if r["status"] == "overdue"),
                     "properties": [{"id": p.id, "name": p.name} for p in props_for(request.user)]})


def settings_for(landlord):
    return PaymentSettings.objects.filter(landlord=landlord).first()


@api_view(["GET"])
def tenant_home(request):
    need(request.user, "tenant")
    t = Tenant.objects.filter(user=request.user).select_related("unit__property__owner").first()
    unit = t.unit if t else None
    charge = t.charges.filter(paid__lt=F("amount")).order_by("year", "month").first() if t else None
    ps = settings_for(unit.property.owner) if unit else None
    mgr = unit.property.managers.first() if unit else None
    return Response({
        "name": request.user.name, "reminder_days": int(cfg("REMINDER_DAYS", 3)), "ref": t.payment_ref if t else "",
        "property": unit.property.name if unit else "", "location": unit.property.location if unit else "",
        "photo": unit.property.photo if unit else "", "unit": unit.name if unit else "", "house_type": unit.house_type if unit else "",
        "move_in": t.move_in.isoformat() if t else "", "rent": float(unit.rent) if unit else 0,
        "due_date": charge.due_date.isoformat() if charge else "", "balance": float(charge.outstanding) if charge else 0,
        "owed": float(sum((c.outstanding for c in t.charges.all()), Decimal("0"))) if t else 0, "pay_mode": cfg("RENT_PAY_MODE", "live"),
        "manager": mgr.name if mgr else "", "manager_email": mgr.email if mgr else "", "manager_phone": mgr.phone if mgr else "", "manager_id": mgr.id if mgr else None,
        "landlord": unit.property.owner.name if unit else "", "landlord_id": unit.property.owner_id if unit else None, "landlord_email": unit.property.owner.email if unit else "", "landlord_phone": unit.property.owner.phone if unit else "",
        "shortcode": ps.shortcode if ps else "", "bank_name": ps.bank_name if ps else "",
        "bank_account_name": ps.bank_account_name if ps else "", "bank_account_number": ps.bank_account_number if ps else ""})



@api_view(["GET"])
def tenant_receipts(request):
    need(request.user, "tenant")
    t = Tenant.objects.filter(user=request.user).select_related("unit__property").first()
    rows = [{"id": p.id, "receipt": p.receipt, "amount": float(p.amount), "method": p.method, "paid_at": p.paid_at.isoformat(),
             "covers": f"{calendar.month_name[p.charge.month]} {p.charge.year}" if p.charge else "Rent"} for p in (t.payments.select_related("charge")[:12] if t else [])]
    nxt = t.charges.filter(paid__lt=F("amount")).order_by("year", "month").first() if t else None
    return Response({"unit": t.unit.name if t and t.unit else "", "property": t.unit.property.name if t and t.unit else "",
                     "manager": (t.unit.property.managers.first().name if t and t.unit and t.unit.property.managers.first() else ""),
                     "manager_email": (t.unit.property.managers.first().email if t and t.unit and t.unit.property.managers.first() else ""),
                     "payments": rows, "next_due": nxt.due_date.isoformat() if nxt else "", "balance": float(nxt.outstanding) if nxt else 0})


# ------------------------------------------------------------------ invites & managers
def invite_link(inv):
    page = "tenant-accept" if inv.role == "tenant" else "manager-accept"
    return f"{settings.FRONTEND_URL}/{page}.html?token={inv.token}"


def mail_invite(inv, welcome=""):
    """Email the invitation. Returns True if sent, False if the email server refused (the invite still exists)."""
    role = "tenant" if inv.role == "tenant" else "property manager"
    where = f"unit {inv.unit.name} at {inv.unit.property.name}" if inv.unit else ", ".join(x.name for x in inv.properties.all())
    body = (f"Hello {inv.name},\n\n{inv.invited_by.name} has invited you to join Makazi Care as a {role}"
            + (f" for {where}" if where else "") + ".\n\n" + (f"{welcome}\n\n" if welcome else "")
            + f"Set up your account here (the link works once and expires on {inv.expires:%d %b %Y}):\n{invite_link(inv)}\n\nMakazi Care")
    try:
        send_mail("You're invited to Makazi Care", body, None, [inv.email])
        return True
    except Exception:
        logging.getLogger(__name__).exception("Invitation email failed")
        return False


@api_view(["GET", "POST"])
def invites(request):
    u, d = request.user, request.data
    if request.method == "GET":
        need(u, "landlord", "admin")
        qs = Invite.objects.filter(role="manager", accepted=False)
        if u.role != "admin": qs = qs.filter(invited_by=u)
        return Response([{"id": i.id, "name": i.name, "email": i.email, "phone": i.phone, "scope": i.scope, "expires": i.expires.isoformat(),
                          "created": i.created.isoformat(), "properties": [{"name": p.name, "units": p.units.count()} for p in i.properties.all()]} for i in qs])
    need(u, *STAFF)
    if not (d.get("name") or "").strip() or not (d.get("email") or "").strip(): raise Bad("Name and email are required.")
    if User.objects.filter(email__iexact=d["email"].strip(), is_active=True).exists(): raise Bad("An account with this email already exists.")
    base = dict(invited_by=u, name=d["name"].strip(), email=d["email"].strip().lower(), phone=d.get("phone", ""))
    if d.get("role") == "tenant":
        need_scope(u, "full")
        unit = Unit.objects.filter(pk=d.get("unit"), property__in=props_for(u)).first()
        if not unit: raise Bad("Choose a unit.")
        try:
            ensure_active(unit.property.owner)
        except Expired:
            if u.role == "landlord": raise
            raise Bad("The landlord's subscription has expired, so new tenants cannot be added right now. Please let the landlord know.")
        if unit.tenants.exists(): raise Bad("That unit is already occupied.")
        inv = Invite.objects.create(role="tenant", unit=unit, **base)
    elif d.get("role") == "manager":
        need(u, "landlord")
        ensure_active(u)
        ps = list(Property.objects.filter(owner=u, pk__in=d.get("properties", [])))
        if not ps: raise Bad("Assign at least one property.")
        inv = Invite.objects.create(role="manager", scope=d.get("scope", "full"), **base)
        inv.properties.set(ps)
    else:
        raise Bad("Unknown role.")
    try:
        res = provision(inv, d.get("welcome", ""))
    except Bad:
        inv.delete()
        raise
    return Response({"id": inv.id, **res}, status=201)


@api_view(["POST", "DELETE"])
def invite_action(request, pk):
    need(request.user, "landlord")
    inv = Invite.objects.filter(pk=pk, invited_by=request.user, accepted=False).first()
    if not inv: raise Bad("Invitation not found.")
    if request.method == "DELETE":
        pending = User.objects.filter(email__iexact=inv.email, must_change_password=True).first()
        if pending: pending.delete()          # they never signed in, so remove the unused account
        inv.delete()
        return Response({"detail": "Invitation revoked."})
    res = provision(inv)
    return Response({**res, "detail": "Login details re-sent." if res["emailed"] else "The email could not be sent."})


@api_view(["GET", "POST"])
@permission_classes([AllowAny])
@authentication_classes([])
def invite_detail(request, token):
    inv = Invite.objects.filter(token=token, accepted=False, expires__gt=timezone.now()).first()
    if not inv: return Response({"detail": "This invitation is invalid, used or expired."}, status=404)
    if request.method == "GET":
        return Response({"name": inv.name, "role": inv.role, "email": inv.email})
    d = dict(request.data, name=inv.name, email=inv.email, phone=inv.phone)
    with transaction.atomic():
        u = make_user(d, inv.role, minlen=10)
        if inv.role == "tenant":
            Tenant.objects.create(user=u, unit=inv.unit)
        else:
            for p in inv.properties.all(): p.managers.add(u)
        inv.accepted = True; inv.save()
    return Response(session(u), status=201)


@api_view(["GET"])
def managers(request):
    need(request.user, "landlord", "admin")
    ms = User.objects.filter(role="manager", must_change_password=False, managed_properties__in=props_for(request.user)).distinct()
    out = []
    for m in ms:
        ps = m.managed_properties.filter(pk__in=props_for(request.user))
        out.append({"id": m.id, "name": m.name, "email": m.email, "phone": m.phone, "since": m.date_joined.isoformat(),
                    "last_login": m.last_login.isoformat() if m.last_login else "",
                    "properties": [{"id": p.id, "name": p.name, "units": p.units.count()} for p in ps]})
    units = sum(p.units.count() for p in props_for(request.user))
    covered = sum(p.units.count() for p in props_for(request.user).filter(managers__isnull=False).distinct())
    return Response({"managers": out, "units": units, "covered": covered,
                     "properties": [{"id": p.id, "name": p.name, "units": p.units.count()} for p in props_for(request.user)]})


@api_view(["GET"])
def manager_directory(request):
    need(request.user, "landlord", "admin")
    return Response([{"id": m.id, "name": m.name, "headline": m.headline, "bio": m.bio, "experience": m.experience_years,
                      "areas": m.service_areas, "skills": m.skills, "types": m.property_types}
                     for m in User.objects.filter(role="manager", listed=True)])


@api_view(["GET", "PUT"])
def manager_profile(request):
    u = request.user
    need(u, "manager")
    if request.method == "PUT":
        d = request.data
        u.headline, u.bio = d.get("headline", "")[:100], d.get("bio", "")[:1000]
        u.experience_years, u.service_areas = int(d.get("experienceYears") or 0), d.get("serviceAreas", "")[:200]
        u.skills, u.property_types, u.listed = d.get("skills", []), d.get("propertyTypes", []), bool(d.get("listed"))
        u.save()
    return Response({"headline": u.headline, "bio": u.bio, "experienceYears": u.experience_years, "serviceAreas": u.service_areas,
                     "skills": u.skills, "propertyTypes": u.property_types, "listed": u.listed})


@api_view(["GET"])
def admin_overview(request):
    need(request.user, "admin")
    out = []
    for l in User.objects.filter(role="landlord").order_by("-date_joined"):
        plist = [prop_dict(p) for p in Property.objects.filter(owner=l).prefetch_related("units__tenants", "managers")]
        info, sub = sub_info(l), l.subscription
        last = l.subscription_payments.filter(status="paid").first()
        out.append({"id": l.id, "name": l.name, "email": l.email, "phone": l.phone, "joined": l.date_joined.isoformat(), "properties": plist,
                    "units": sum(p["units"] for p in plist), "tenants": Tenant.objects.filter(unit__property__owner=l).count(),
                    "subscription": {**info, "covered_units": sub.covered_units, "monthly": float(rate() * billed_units(l)),
                                     "last_payment": {"date": last.created.isoformat(), "amount": float(last.amount), "receipt": last.receipt} if last else None}})
    st = [l["subscription"]["status"] for l in out]
    soon = sum(1 for l in out if l["subscription"]["status"] in ("trial", "active", "grace") and l["subscription"]["days_left"] <= 7)
    revenue = SubscriptionPayment.objects.filter(status="paid").aggregate(t=Sum("amount"))["t"] or 0
    return Response({"stats": {"landlords": len(out), "properties": Property.objects.count(), "units": Unit.objects.count(),
                               "tenants": Tenant.objects.count(), "managers": User.objects.filter(role="manager").count(),
                               "admins": User.objects.filter(role="admin").count(), "subscribed": st.count("active"), "trial": st.count("trial"),
                               "expired": st.count("expired"), "expiring_soon": soon, "revenue": float(revenue)}, "landlords": out})


@api_view(["POST"])
def admin_send_reminders(request):
    """Send the "rent due soon" emails now (the same job the daily command runs)."""
    need(request.user, "admin")
    return Response(reminders.send_due_reminders())


# ------------------------------------------------------------------ payments
def urls_for(ps):
    base = f"{settings.PUBLIC_API_ORIGIN}/api/pay/c2b/{ps.callback_token}"   # Daraja rejects URLs containing the word "mpesa"
    return {"confirmationUrl": base + "/confirmation/", "validationUrl": base + "/validation/"}


@api_view(["GET", "PUT"])
def payment_settings(request):
    need(request.user, "landlord")
    ps, _ = PaymentSettings.objects.get_or_create(landlord=request.user)
    if request.method == "PUT":
        d = request.data
        code = str(d.get("shortCode", "")).strip()
        if not (code.isdigit() and 5 <= len(code) <= 7): raise Bad("Your Till number must be 5 to 7 digits.")
        if code != ps.shortcode: ps.callback_token = new_token()     # a new PayBill number needs new private URLs
        ps.shortcode, ps.kind, ps.bank_name = code, "till", d.get("bankName", "")[:80]
        ps.bank_account_name, ps.bank_account_number = d.get("bankAccountName", "")[:120], d.get("bankAccountNumber", "")[:40]
        for src, dst in (("consumerKey", "consumer_key"), ("consumerSecret", "consumer_secret"), ("passkey", "passkey")):
            if (d.get(src) or "").strip(): setattr(ps, dst, d[src].strip()[:250])          # only replaced when something is typed
        if "storeNumber" in d:
            sn = str(d.get("storeNumber") or "").strip()
            if sn and not (sn.isdigit() and 5 <= len(sn) <= 7): raise Bad("The store (head office) number must be 5 to 7 digits.")
            ps.store_number = sn
        ps.save()
    return Response({"shortCode": ps.shortcode, "bankName": ps.bank_name, "bankAccountName": ps.bank_account_name,
                     "bankAccountNumber": ps.bank_account_number, "env": settings.MPESA_ENV, "kind": ps.kind,
                     "hasKeys": bool(ps.consumer_key and ps.consumer_secret and ps.passkey), "payMode": cfg("RENT_PAY_MODE", "live"),
                     "storeNumber": ps.store_number, "liveChecks": live_checks(ps),
                     "daraja": bool(settings.MPESA_CONSUMER_KEY and settings.MPESA_CONSUMER_SECRET),
                     "https": settings.PUBLIC_API_ORIGIN.startswith("https://"), **(urls_for(ps) if ps.shortcode else {})})


@api_view(["POST"])
def generate_charges(request):
    need(request.user, "landlord")
    ensure_active(request.user)
    d = request.data
    month, year, due = int(d.get("month", 0)), int(d.get("year", 0)), day(d.get("dueDate"), "due date")
    if not 1 <= month <= 12: raise Bad("Month must be 1-12.")
    made = 0
    for t in tenants_for(request.user).filter(unit__isnull=False):
        _, new = RentCharge.objects.get_or_create(tenant=t, month=month, year=year, defaults={"due_date": due, "amount": t.unit.rent})
        made += new
    return Response({"created": made})


@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
def c2b_validation(request, token):
    return Response({"ResultCode": 0, "ResultDesc": "Accepted"})


@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
def c2b_confirmation(request, token):
    """Daraja C2B confirmation: apply the payment to the tenant's oldest unpaid charge(s)."""
    ps = PaymentSettings.objects.filter(callback_token=token).first()
    if not ps: return Response({"detail": "Unknown callback"}, status=404)
    d = request.data
    if ps.shortcode and str(d.get("BusinessShortCode", ps.shortcode)) != ps.shortcode:
        return Response({"ResultCode": 0, "ResultDesc": "Accepted"})
    trans = str(d.get("TransID", "")).strip()
    t = (Tenant.objects.filter(payment_ref=str(d.get("BillRefNumber", "")).strip().upper(), unit__property__owner=ps.landlord).first()
         or match_by_phone(ps.landlord, d.get("MSISDN")))
    if trans and not t:
        logging.getLogger(__name__).warning("C2B payment %s has an unknown account reference %r", trans, d.get("BillRefNumber"))
    if trans and t and not Payment.objects.filter(receipt=trans).exists():
        left, first = Decimal(str(d.get("TransAmount", 0))), None
        with transaction.atomic():
            for c in t.charges.select_for_update().order_by("year", "month"):
                if left <= 0: break
                take = min(left, c.outstanding)
                if take > 0:
                    c.paid += take; c.save(); left -= take; first = first or c
            Payment.objects.create(tenant=t, charge=first, amount=Decimal(str(d.get("TransAmount", 0))), receipt=trans,
                                   payer_phone=str(d.get("MSISDN", ""))[:20])
        notify([t.user], "Payment received", f"KES {Decimal(str(d.get('TransAmount', 0))):,.0f} · receipt {trans}", "tenantreceipts.html")
        notify([ps.landlord], f"Payment from {t.user.name}", f"KES {Decimal(str(d.get('TransAmount', 0))):,.0f} · {trans}", "paymentreport.html")
    return Response({"ResultCode": 0, "ResultDesc": "Accepted"})


def month_rows(u, month, year, include_unbilled=False):
    tenants = tenants_for(u).filter(unit__isnull=False)
    qs = RentCharge.objects.filter(tenant__in=tenants, month=month, year=year).select_related("tenant__user", "tenant__unit__property")
    rows, billed = [], set()
    for c in qs:
        billed.add(c.tenant_id)
        p = c.payments.first()
        st = "paid" if c.outstanding <= 0 else ("overdue" if c.overdue else ("partial" if c.paid > 0 else "pending"))
        rows.append({"id": c.id, "charge_id": c.id, "tenant_id": c.tenant_id, "tenant": c.tenant.user.name, "email": c.tenant.user.email,
                     "unit": c.tenant.unit.name, "property": c.tenant.unit.property.name, "property_id": c.tenant.unit.property_id,
                     "amount": float(c.amount), "paid": float(c.paid), "due": c.due_date.isoformat(), "status": st,
                     "paid_at": p.paid_at.isoformat() if p else "", "method": p.method if p else ""})
    if include_unbilled:                                 # tenants with no rent charge yet for this month still show up as unpaid
        end = date(year, month, calendar.monthrange(year, month)[1])
        for t in tenants.select_related("user", "unit__property"):
            if t.pk not in billed and t.move_in <= end:
                rows.append({"id": None, "charge_id": None, "tenant_id": t.pk, "tenant": t.user.name, "email": t.user.email, "unit": t.unit.name,
                             "property": t.unit.property.name, "property_id": t.unit.property_id, "amount": float(t.unit.rent), "paid": 0.0,
                             "due": "", "status": "unbilled", "paid_at": "", "method": ""})
    rows.sort(key=lambda r: (r["property"], r["unit"]))
    return rows


@api_view(["GET"])
def payment_report(request):
    need(request.user, *STAFF)
    today = timezone.localdate()
    month, year = int(request.GET.get("month") or today.month), int(request.GET.get("year") or today.year)
    rows = month_rows(request.user, month, year, include_unbilled=True)
    exp, col = sum(r["amount"] for r in rows), sum(r["paid"] for r in rows)
    trend = []
    for m in range(1, 13):
        rs = RentCharge.objects.filter(tenant__in=tenants_for(request.user), month=m, year=year)
        e = sum(float(c.amount) for c in rs); p = sum(float(c.paid) for c in rs)
        trend.append({"month": m, "rate": round(100 * p / e) if e else 0})
    return Response({"rows": rows, "expected": exp, "collected": col, "balance": exp - col, "rate": round(100 * col / exp) if exp else 0,
                     "trend": trend, "properties": [{"id": p.id, "name": p.name} for p in props_for(request.user)]})


@api_view(["GET"])
def dashboard(request):
    need(request.user, *STAFF)
    u, today = request.user, timezone.localdate()
    rows = month_rows(u, today.month, today.year)
    exp, col = sum(r["amount"] for r in rows), sum(r["paid"] for r in rows)
    p = property_qs(u).first()
    mt = MaintenanceRequest.objects.filter(tenant__in=tenants_for(u)).exclude(status="resolved").select_related("tenant__user", "tenant__unit")[:3]
    return Response({
        "property": prop_dict(p) if p else None, "month": f"{calendar.month_name[today.month]} {today.year}",
        "expected": exp, "collected": col, "balance": exp - col, "rate": round(100 * col / exp) if exp else 0,
        "units_paid": sum(1 for r in rows if r["status"] == "paid"), "units_open": sum(1 for r in rows if r["status"] != "paid"),
        "overdue": [r for r in rows if r["status"] == "overdue"][:3],
        "pending_extensions": ExtensionRequest.objects.filter(tenant__in=tenants_for(u), status="pending").count(),
        "requests": [{"title": m.title, "unit": m.tenant.unit.name if m.tenant.unit else "", "tenant": m.tenant.user.name, "status": m.status, "note": m.description} for m in mt],
        "unit_count": sum(x.units.count() for x in props_for(u))})


# ------------------------------------------------------------------ tenant requests
def req_scope(model, u):
    return model.objects.filter(tenant__in=tenants_for(u)).select_related("tenant__user", "tenant__unit__property")


def base(r):
    t = r.tenant
    return {"id": r.id, "tenant": t.user.name, "email": t.user.email, "phone": t.user.phone, "unit": t.unit.name if t.unit else "",
            "property": t.unit.property.name if t.unit else "", "property_id": t.unit.property_id if t.unit else None,
            "status": r.status, "created": r.created.isoformat()}


def decide(request, model, pk, ok_value):
    need(request.user, *STAFF)
    need_scope(request.user, *((("full", "maintenance")) if model is MaintenanceRequest else (("full",))))
    r = req_scope(model, request.user).filter(pk=pk).first()
    if not r: raise Bad("Request not found.")
    if request.data.get("status") not in ok_value: raise Bad("Invalid status.")
    return r


@api_view(["GET", "POST"])
def extensions(request):
    u = request.user
    if request.method == "POST":
        need(u, "tenant")
        t = Tenant.objects.get(user=u)
        days = int(request.data.get("days") or 0)
        if not 1 <= days <= 14: raise Bad("Choose 1 to 14 extra days.")
        c = t.charges.filter(paid__lt=F("amount")).order_by("year", "month").first()
        due = c.due_date if c else timezone.localdate()
        e = ExtensionRequest.objects.create(tenant=t, charge=c, extra_days=days, new_due_date=due + timedelta(days=days),
                                        plan=request.data.get("plan", "full"), reason=request.data.get("reason", "")[:60], notes=request.data.get("notes", "")[:300])
        notify(staff_of(t), f"Extension request from {u.name}", f"{days} extra days · {t.unit.name if t.unit else ''}", "extensionrequests.html")
        return Response({"detail": "Extension request sent.", "ref": f"EXT-{e.created:%y%m}-{t.unit.name if t.unit else e.pk}"}, status=201)
    out = []
    for r in req_scope(ExtensionRequest, u):
        c = r.charge
        out.append({**base(r), "extra_days": r.extra_days, "new_due": r.new_due_date.isoformat(), "plan": r.plan, "reason": r.reason, "notes": r.notes,
                    "rent": float(r.tenant.unit.rent) if r.tenant.unit else 0, "due": c.due_date.isoformat() if c else "",
                    "ref": f"EXT-{r.created:%y%m}-{r.tenant.unit.name if r.tenant.unit else r.pk}",
                    "months": max(1, (timezone.localdate() - r.tenant.move_in).days // 30),
                    "overdue_count": sum(1 for x in r.tenant.charges.all() if x.overdue),
                    "prior": r.tenant.extensions.filter(status="approved").exclude(pk=r.pk).count()})
    return Response(out)


@api_view(["PATCH"])
def extension_decide(request, pk):
    r = decide(request, ExtensionRequest, pk, ("approved", "denied"))
    r.status = request.data["status"]; r.save()
    notify([r.tenant.user], f"Extension request {r.get_status_display().lower()}", f"New due date: {r.new_due_date:%d %b %Y}" if r.status == "approved" else "", "tenanthomepage.html")
    audit(request.user, f"Extension {r.status}", r.tenant.user.name)
    if r.status == "approved" and r.charge:
        r.charge.due_date = r.new_due_date; r.charge.reminded_at = None; r.charge.save()
    return Response({"detail": "Updated."})


@api_view(["GET", "POST"])
def relocations(request):
    u = request.user
    if request.method == "POST":
        need(u, "tenant")
        d = request.data
        nu = Unit.objects.filter(pk=d.get("new_unit") or 0, property__in=props_for(u)).first() if d.get("move_type") == "another-unit" else None
        rq = RelocationRequest.objects.create(new_unit=nu, tenant=Tenant.objects.get(user=u), move_type=d.get("move_type", "another-unit"),
                                         move_date=day(d.get("move_date"), "move date"), notes=d.get("notes", "")[:500])
        notify(staff_of(rq.tenant), f"Relocation request from {u.name}", rq.notes[:100], "extensionrequests.html")
        return Response({"detail": "Request sent.", "ref": f"R-{1000 + rq.pk}"}, status=201)
    return Response([{**base(r), "move_type": r.move_type, "move_date": r.move_date.isoformat(), "notes": r.notes, "ref": f"R-{1000 + r.pk}", "new_unit": r.new_unit.name if r.new_unit else ""}
                     for r in req_scope(RelocationRequest, u)])


@api_view(["PATCH"])
def relocation_decide(request, pk):
    r = decide(request, RelocationRequest, pk, ("approved", "denied"))
    r.status = request.data["status"]; r.save()
    msg, t = "Updated.", r.tenant
    if r.status == "approved":
        if r.move_type == "moving-out":
            do_move_out(t, request.user); msg = f"Approved. {t.user.name} has been moved out."
        elif r.new_unit and not r.new_unit.tenants.exists() and props_for(request.user).filter(pk=r.new_unit.property_id).exists():
            t.unit = r.new_unit; t.save(); msg = f"Approved. {t.user.name} has been moved to {r.new_unit.name}."
        else:
            msg = "Approved. No vacant unit was chosen, so please move the tenant yourself if needed."
    notify([t.user], f"Relocation request {r.get_status_display().lower()}", msg, "tenanthomepage.html")
    audit(request.user, f"Relocation {r.status}", t.user.name)
    return Response({"detail": msg})


def maint_dict(m):
    return {**base(m), "code": m.code, "title": m.title, "description": m.description, "category": m.category, "urgency": m.urgency,
            "visit_date": m.visit_date.isoformat() if m.visit_date else "", "visit_slot": m.visit_slot, "note": m.manager_note,
            "manager": (m.tenant.unit.property.managers.first().name if m.tenant.unit and m.tenant.unit.property.managers.first() else "")}


@api_view(["GET", "POST"])
def maintenance(request):
    u = request.user
    if request.method == "POST":
        need(u, "tenant")
        d = request.data
        if not (d.get("title") or "").strip(): raise Bad("Please give the issue a title.")
        m = MaintenanceRequest.objects.create(tenant=Tenant.objects.get(user=u), title=d["title"][:120], description=d.get("description", ""),
                                              category=d.get("category", ""), urgency=d.get("urgency", ""), access_ok=bool(d.get("access_ok")),
                                              phone=d.get("phone", ""), preferred_date=d.get("visit_date", ""), preferred_slot=d.get("visit_slot", ""))
        notify(staff_of(m.tenant), f"New maintenance request: {m.title}", f"{u.name} · {m.tenant.unit.name if m.tenant.unit else ''}", "pmrequests.html")
        return Response(maint_dict(m), status=201)
    return Response([maint_dict(m) for m in req_scope(MaintenanceRequest, u)])


@api_view(["PATCH"])
def maintenance_update(request, pk):
    m = decide(request, MaintenanceRequest, pk, [s for s, _ in MaintenanceRequest.STATUS])
    d = request.data
    m.status = d["status"]
    if d.get("visit_date"): m.visit_date = day(d["visit_date"], "visit date")
    m.visit_slot, m.manager_note = d.get("visit_slot", m.visit_slot), d.get("note", m.manager_note)
    m.save()
    notify([m.tenant.user], f"{m.code}: {m.get_status_display()}", (f"Visit: {m.visit_date:%d %b} {m.visit_slot}. " if m.visit_date else "") + (m.manager_note or ""), "maintenance.html")
    return Response(maint_dict(m))


@api_view(["GET"])
def marketplace(request):
    """Managers browse apartments, their landlords, and whether each already has a manager."""
    need(request.user, "manager", "admin")
    out = []
    mine = {r.property_id: r.status for r in ManagerRequest.objects.filter(manager=request.user)}
    for p in Property.objects.select_related("owner").prefetch_related("units__tenants", "managers"):
        d = prop_dict(p)
        d.pop("managers", None); d.pop("unit_list", None)          # do not expose other managers' names
        d["landlord"] = {"name": p.owner.name, "email": p.owner.email, "phone": p.owner.phone}
        d["status"] = "yours" if request.user in p.managers.all() else ("managed" if p.managers.all() else "open")
        d["my_request"] = mine.get(p.id, "")
        out.append(d)
    return Response(out)


def own_settings(user):
    need(user, "landlord")
    ps = PaymentSettings.objects.filter(landlord=user).first()
    if not ps or not ps.shortcode: raise Bad("Save your PayBill number first.")
    return ps


@api_view(["POST"])
def register_c2b_urls(request):
    """Register this landlord's confirmation/validation URLs with Safaricom (Daraja C2B Register URL)."""
    ps = own_settings(request.user)
    if not (settings.MPESA_CONSUMER_KEY and settings.MPESA_CONSUMER_SECRET):
        raise Bad("Daraja keys are missing. Add MPESA_CONSUMER_KEY and MPESA_CONSUMER_SECRET to backend/.env and restart the server.")
    if not settings.PUBLIC_API_ORIGIN.startswith("https://"):
        raise Bad("Daraja only accepts public HTTPS URLs. Set PUBLIC_API_ORIGIN to your ngrok/HTTPS address in backend/.env, restart, then save your payment details again.")
    u = urls_for(ps)
    try:
        res = daraja.register_urls(ps.shortcode, u["confirmationUrl"], u["validationUrl"])
    except daraja.DarajaError as e:
        raise Bad(str(e))
    return Response({"detail": res.get("ResponseDescription") or "URLs registered with Safaricom.", "raw": res})


@api_view(["POST"])
def simulate_payment(request):
    """Sandbox only: simulate a tenant paying the PayBill so the whole flow can be tested without a phone."""
    if settings.MPESA_ENV != "sandbox": raise Bad("Simulation is only available in the Daraja sandbox.")
    ps = own_settings(request.user)
    amount, ref = num(request.data.get("amount"), "amount"), (request.data.get("ref") or "").strip().upper()
    if amount <= 0 or not ref: raise Bad("Enter an amount and the tenant's account reference.")
    if not Tenant.objects.filter(payment_ref=ref, unit__property__owner=request.user).exists():
        raise Bad("None of your tenants has that account reference.")
    try:
        res = daraja.simulate(ps.shortcode, amount, ref, "254708374149")
    except daraja.DarajaError as e:
        raise Bad(str(e))
    return Response({"detail": res.get("ResponseDescription") or "Payment simulated. It should appear within a few seconds.", "raw": res})


# ------------------------------------------------------------------ landlord subscription
def cfg(name, default):
    return getattr(settings, name, default)


PLAN_MONTHS = (1, 3, 6, 12)


def sub_info(landlord):
    """trial -> active -> grace -> expired. Tenants' rent payments are always recorded whatever this says."""
    now = timezone.now()
    sub, _ = Subscription.objects.get_or_create(landlord=landlord, defaults={"trial_ends": now + timedelta(days=int(cfg("TRIAL_DAYS", 14)))})
    ended, grace = sub.paid_until or sub.trial_ends, timedelta(days=int(cfg("GRACE_DAYS", 3)))
    if sub.paid_until and sub.paid_until > now: status, until = "active", sub.paid_until
    elif not sub.paid_until and sub.trial_ends > now: status, until = "trial", sub.trial_ends
    elif now <= ended + grace: status, until = "grace", ended + grace
    else: status, until = "expired", ended
    return {"status": status, "until": until.isoformat(), "days_left": max(0, math.ceil((until - now).total_seconds() / 86400))}


def ensure_active(landlord):
    if sub_info(landlord)["status"] == "expired":
        raise Expired("Your subscription has expired. Renew it on the Subscription page to continue.")


def msisdn(raw):
    d = re.sub(r"\D", "", raw or "")
    if len(d) == 10 and d.startswith("0"): d = "254" + d[1:]
    elif len(d) == 9 and d[0] in "71": d = "254" + d
    if not (len(d) == 12 and d.startswith("254")): raise Bad("Enter a valid Safaricom number, for example 0712345678.")
    return d


def callback_secret():
    import hashlib
    return hashlib.sha256(("sub:" + settings.SECRET_KEY).encode()).hexdigest()[:24]


def rate():
    return Decimal(str(cfg("PRICE_PER_UNIT", 50)))          # KES per unit per month


def unit_count(landlord):
    return Unit.objects.filter(property__owner=landlord).count()


def billed_units(landlord):
    return max(unit_count(landlord), int(cfg("MIN_UNITS", 20)))


def check_capacity(landlord, adding):
    """While subscribed, a landlord can only hold as many units as the plan covers (the trial is unlimited)."""
    if sub_info(landlord)["status"] in ("active", "grace"):
        covered, total = landlord.subscription.covered_units, unit_count(landlord) + adding
        if total > covered:
            raise Bad(f"Your plan covers {covered} units and this would make {total}. Add units (or renew) on the Subscription page first.")


@api_view(["GET"])
def subscription(request):
    need(request.user, "landlord")
    u = request.user
    info, units = sub_info(u), billed_units(u)
    monthly = rate() * units
    hist = [{"id": x.id, "kind": x.kind, "months": x.months, "units": x.units, "amount": float(x.amount), "status": x.status, "receipt": x.receipt,
             "failure": x.failure, "created": x.created.isoformat()} for x in u.subscription_payments.all()[:12]]
    return Response({**info, "rate": float(rate()), "min_units": int(cfg("MIN_UNITS", 20)), "current_units": unit_count(u), "covered_units": u.subscription.covered_units,
                     "billed_units": units, "price": float(monthly), "can_topup": info["status"] == "active", "trial_days": int(cfg("TRIAL_DAYS", 14)),
                     "plans": [{"months": m, "amount": float(monthly * m)} for m in PLAN_MONTHS], "history": hist})


@api_view(["POST"])
def subscription_pay(request):
    need(request.user, "landlord")
    u, d = request.user, request.data
    phone = msisdn(d.get("phone"))
    if not (settings.MPESA_CONSUMER_KEY and settings.MPESA_CONSUMER_SECRET and cfg("MPESA_SHORTCODE", "") and cfg("MPESA_PASSKEY", "")):
        raise Bad("Online payment is not configured yet. The platform owner must add the Daraja keys, shortcode and passkey to backend/.env.")
    if not settings.PUBLIC_API_ORIGIN.startswith("https://"):
        raise Bad("Safaricom needs a public HTTPS address to confirm payments. Set PUBLIC_API_ORIGIN in backend/.env.")
    if d.get("kind") == "topup":          # more units for the rest of the current period, charged pro rata
        info = sub_info(u)
        if info["status"] != "active": raise Bad("Adding units is only possible while your subscription is active. Renew instead.")
        extra = int(d.get("units") or 0)
        if not 1 <= extra <= 1000: raise Bad("Enter how many extra units you need (1 to 1000).")
        kind, months, units, desc = "topup", 0, extra, "Top-up"
        amount = Decimal(max(1, math.ceil(rate() * extra * info["days_left"] / 30)))
    else:
        months = int(d.get("months") or 0)
        if months not in PLAN_MONTHS: raise Bad("Choose a valid period.")
        kind, units, desc = "renewal", billed_units(u), "Subscription"
        amount = rate() * units * months
    pay = SubscriptionPayment.objects.create(landlord=u, kind=kind, months=months, units=units, amount=amount, phone=phone)
    try:
        res = daraja.stk_push(phone, pay.amount, f"SUB{u.id}", desc, f"{settings.PUBLIC_API_ORIGIN}/api/pay/subscription/{callback_secret()}/")
    except daraja.DarajaError as e:
        pay.status, pay.failure = "failed", str(e)[:120]; pay.save()
        raise Bad(str(e))
    pay.checkout_request_id = res.get("CheckoutRequestID", ""); pay.save()
    if not pay.checkout_request_id:
        pay.status, pay.failure = "failed", str(res.get("errorMessage") or res.get("ResponseDescription") or "Safaricom did not accept the request")[:120]; pay.save()
        raise Bad(pay.failure)
    return Response({"id": pay.id, "detail": "Check your phone and enter your M-Pesa PIN to confirm."}, status=201)


@api_view(["GET"])
def subscription_payment(request, pk):
    need(request.user, "landlord")
    pay = SubscriptionPayment.objects.filter(pk=pk, landlord=request.user).first()
    if not pay: raise Bad("Payment not found.")
    return Response({"status": pay.status, "failure": pay.failure, "receipt": pay.receipt})


@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
def subscription_callback(request, secret):
    """Safaricom reports the result of the subscription prompt here."""
    if secret != callback_secret(): return Response({"detail": "Not found"}, status=404)
    cb = (request.data.get("Body") or {}).get("stkCallback") or {}
    pay = SubscriptionPayment.objects.filter(checkout_request_id=cb.get("CheckoutRequestID") or "-").first()
    if pay and pay.status == "pending":
        if cb.get("ResultCode") == 0:
            items = {i.get("Name"): i.get("Value") for i in (cb.get("CallbackMetadata") or {}).get("Item", [])}
            with transaction.atomic():
                pay.status, pay.receipt = "paid", str(items.get("MpesaReceiptNumber", ""))[:30]; pay.save()
                sub = Subscription.objects.select_for_update().get(landlord=pay.landlord)
                if pay.kind == "topup":
                    sub.covered_units += pay.units
                else:
                    sub.paid_until = max(timezone.now(), sub.paid_until or sub.trial_ends) + timedelta(days=30 * pay.months)
                    sub.covered_units = pay.units
                sub.save()
            notify([pay.landlord], "Subscription payment received", f"Receipt {pay.receipt}", "subscription.html")
        else:
            pay.status, pay.failure = "failed", str(cb.get("ResultDesc", ""))[:120]; pay.save()
    return Response({"ResultCode": 0, "ResultDesc": "Accepted"})


# ------------------------------------------------------------------ onboarding: account + temporary password + email
def temp_password():
    import secrets
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"      # no look-alike characters
    return "".join(secrets.choice(alphabet) for _ in range(10))


def real_email():
    return "smtp" in settings.EMAIL_BACKEND.lower()


def try_send(subject, body, to):
    """Send one email through the configured server. Returns (True, "") or (False, plain-English reason)."""
    log = logging.getLogger(__name__)
    try:
        send_mail(subject, body, None, [to])
        return True, ""
    except smtplib.SMTPAuthenticationError:
        log.exception("Email to %s failed", to)
        return False, "Gmail rejected the sign-in: check EMAIL_HOST_USER and EMAIL_HOST_PASSWORD in backend/.env (it must be a Gmail app password)"
    except smtplib.SMTPSenderRefused:
        log.exception("Email to %s failed", to)
        return False, "the sender address was rejected: EMAIL_HOST_USER must be the same Gmail account the app password belongs to"
    except smtplib.SMTPRecipientsRefused:
        log.exception("Email to %s failed", to)
        return False, "the email provider rejected the recipient's address"
    except (smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected, TimeoutError, ConnectionError, socket.gaierror, socket.timeout):
        log.exception("Email to %s failed", to)
        return False, "the server could not reach the email provider: check the internet connection and that port 587 is not blocked"
    except Exception as e:
        log.exception("Email to %s failed", to)
        return False, f"the email server refused the message ({type(e).__name__}); see the Django terminal for details"


def deliver(user, pw, inviter, where, welcome=""):
    """Email the login details. If email is not working, hand the details back so they can be shared by hand."""
    role = {"tenant": "a tenant", "manager": "a property manager"}.get(user.role, "a user")
    login = f"{settings.FRONTEND_URL}/authpage.html"
    body = (f"Hello {user.name},\n\n{inviter} has added you to Makazi Care as {role}" + (f" for {where}" if where else "") + ".\n\n"
            + (f"{welcome}\n\n" if welcome else "")
            + f"Sign in here: {login}\nChoose the \"{'Tenant' if user.role == 'tenant' else 'Property manager'}\" portal.\n\nEmail: {user.email}\nTemporary password: {pw}\n\n"
            "You will be asked to choose your own password the first time you sign in.\n\nMakazi Care")
    emailed, reason = False, ""
    if not real_email():
        reason = "email is not set up on the server yet"
    else:
        emailed, reason = try_send("Your Makazi Care login details", body, user.email)
    return {"emailed": emailed, "reason": reason, "email": user.email, "login": login, "temp_password": None if emailed else pw}


def provision(inv, welcome=""):
    """Create (or refresh) the account behind an invitation, then email the login details."""
    pw = temp_password()
    user = User.objects.filter(email__iexact=inv.email).first()
    if user and user.is_active and not user.must_change_password:
        raise Bad("This person already has an account.")
    if user:
        user.set_password(pw); user.must_change_password = True; user.is_active = True; user.save()
        if inv.role == "tenant":
            if inv.unit and inv.unit.tenants.exclude(user=user).exists(): raise Bad("That unit is now occupied.")
            Tenant.objects.update_or_create(user=user, defaults={"unit": inv.unit, "moved_out": None, "move_in": timezone.localdate()})
        else:
            user.manager_scope = inv.scope; user.save()
            for p in inv.properties.all(): p.managers.add(user)
    else:
        if inv.unit and inv.unit.tenants.exists(): raise Bad("That unit is now occupied.")
        user = User.objects.create_user(inv.email.lower(), pw, name=inv.name, role=inv.role, phone=inv.phone, must_change_password=True,
                                 manager_scope=inv.scope if inv.role == "manager" else "full")
        if inv.role == "tenant": Tenant.objects.create(user=user, unit=inv.unit)
        else:
            for p in inv.properties.all(): p.managers.add(user)
    where = f"unit {inv.unit.name} at {inv.unit.property.name}" if inv.unit else ", ".join(x.name for x in inv.properties.all())
    contact = ""
    if inv.role == "tenant" and inv.unit:
        pm = inv.unit.property.managers.first()
        who = pm or inv.unit.property.owner
        contact = f"Your {'property manager' if pm else 'landlord'} is {who.name} ({who.email}{', ' + who.phone if who.phone else ''}). You can message them inside Makazi Care."
    return deliver(user, pw, inv.invited_by.name, where, (welcome + "\n\n" if welcome else "") + contact)


@api_view(["POST"])
def tenant_resend(request, pk):
    need(request.user, "landlord", "manager")
    need_scope(request.user, "full")
    t = tenants_for(request.user).filter(pk=pk).first()
    if not t: raise Bad("Tenant not found.")
    if not t.user.must_change_password: raise Bad("This tenant has already chosen their own password. Use Forgot password if they cannot sign in.")
    pw = temp_password(); t.user.set_password(pw); t.user.save()
    return Response(deliver(t.user, pw, request.user.name, f"unit {t.unit.name} at {t.unit.property.name}" if t.unit else ""))


@api_view(["POST"])
def change_password(request):
    """First sign-in: swap the temporary password for one the person chooses."""
    u, d = request.user, request.data
    if not u.check_password(d.get("currentPassword") or ""): raise Bad("The temporary password is not correct.")
    new = d.get("password") or ""
    if len(new) < 10 or new != d.get("confirmPassword"): raise Bad("Passwords must match and be at least 10 characters.")
    if new == d.get("currentPassword"): raise Bad("Choose a password different from the temporary one.")
    u.set_password(new); u.must_change_password = False; u.save()
    Token.objects.filter(user=u).delete()
    for inv in Invite.objects.filter(email__iexact=u.email, accepted=False):
        notify([inv.invited_by], f"{u.name} has signed in", "Their account is now active.", "tenantslist.html" if u.role == "tenant" else "propertymanagerlist.html")
    Invite.objects.filter(email__iexact=u.email, accepted=False).update(accepted=True)
    return Response(session(u))


# ================================================================== helpers: notifications, audit, scopes, photos, move-out
def staff_of(tenant):
    """The landlord and property managers responsible for a tenant."""
    if not tenant or not tenant.unit: return []
    return [tenant.unit.property.owner] + list(tenant.unit.property.managers.all())


def notify(users, title, body="", link=""):
    """In-app notification. Never lets a notification problem break the real action."""
    try:
        seen = set()
        for u in users:
            if u and u.pk not in seen:
                seen.add(u.pk)
                Notification.objects.create(user=u, title=str(title)[:160], body=str(body or ""), link=link[:120])
    except Exception:
        logging.getLogger(__name__).exception("Could not create notification")


def audit(user, action, target=""):
    try:
        AuditLog.objects.create(actor=user if getattr(user, "pk", None) else None, actor_name=getattr(user, "name", "") or "system",
                                action=str(action)[:80], target=str(target)[:200])
    except Exception:
        logging.getLogger(__name__).exception("Could not write audit log")


def need_scope(u, *scopes):
    """Property managers can be limited (full / maintenance / inspections)."""
    if u.role == "manager" and u.manager_scope not in scopes:
        raise PermissionDenied("Your manager permissions do not allow this action.")


def save_photo(raw):
    """Keep uploaded photos as files in backend/media, not inside the database. Plain URLs are kept as they are."""
    raw = (raw or "").strip()
    if not raw.startswith("data:image/"):
        return raw[:500]
    try:
        head, b64 = raw.split(",", 1)
        ext = {"jpeg": "jpg", "jpg": "jpg", "png": "png", "webp": "webp"}[head.split("/")[1].split(";")[0].lower()]
        data = base64.b64decode(b64)
    except Exception:
        raise Bad("That image could not be read. Use a JPG, PNG or WebP photo.")
    if len(data) > 1_500_000: raise Bad("Photo is too large (max 1.5 MB).")
    store = FileSystemStorage(location=str(settings.BASE_DIR / "media"), base_url="/media/")
    return store.url(store.save(f"properties/{uuid.uuid4().hex}.{ext}", ContentFile(data)))


def do_move_out(t, actor):
    """End a tenancy: free the unit and switch off the account (their history stays)."""
    t.moved_out, t.unit = timezone.localdate(), None
    t.save()
    t.user.is_active = False; t.user.save()
    Token.objects.filter(user=t.user).delete()
    audit(actor, "Moved out tenant", t.user.name)


# ================================================================== notifications and messages
@api_view(["GET"])
def notifications(request):
    u = request.user
    out = {"unread": u.notifications.filter(read=False).count(), "messages": u.received_messages.filter(read=False).count()}
    if not request.GET.get("count"):
        out["items"] = [{"id": n.id, "title": n.title, "body": n.body, "link": n.link, "read": n.read, "created": n.created.isoformat()} for n in u.notifications.all()[:40]]
    return Response(out)


@api_view(["POST"])
def notifications_read(request):
    qs = request.user.notifications.filter(read=False)
    if request.data.get("id"): qs = qs.filter(pk=request.data["id"])
    qs.update(read=True)
    return Response({"detail": "ok"})


def contacts_for(u):
    """People this user may message: those connected through the same properties."""
    out = {}
    def add(x, label):
        if x and x.pk != u.pk and x.is_active: out[x.pk] = {"id": x.pk, "name": x.name, "role": label, "email": x.email}
    if u.role == "tenant":
        t = Tenant.objects.filter(user=u).select_related("unit__property__owner").first()
        if t and t.unit:
            add(t.unit.property.owner, "Landlord")
            for m in t.unit.property.managers.all(): add(m, "Property manager")
    elif u.role in ("landlord", "manager"):
        for p in props_for(u).select_related("owner").prefetch_related("managers"):
            add(p.owner, "Landlord")
            for m in p.managers.all(): add(m, "Property manager")
        for t in tenants_for(u): add(t.user, "Tenant")
    return list(out.values())


@api_view(["GET"])
def contacts(request):
    return Response(contacts_for(request.user))


@api_view(["GET", "POST"])
def messages(request):
    u = request.user
    allowed = {c["id"]: c for c in contacts_for(u)}
    if request.method == "POST":
        to, body = int(request.data.get("to") or 0), (request.data.get("body") or "").strip()
        if to not in allowed: raise Bad("You can only message people connected to your properties.")
        if not body: raise Bad("Write a message first.")
        m = Message.objects.create(sender=u, recipient_id=to, body=body[:2000])
        return Response({"id": m.id}, status=201)
    other = request.GET.get("with")
    if other:
        other = int(other)
        if other not in allowed: raise Bad("You cannot message this person.")
        qs = Message.objects.filter(Q(sender=u, recipient_id=other) | Q(sender_id=other, recipient=u)).order_by("created")
        Message.objects.filter(sender_id=other, recipient=u, read=False).update(read=True)
        return Response([{"id": m.id, "mine": m.sender_id == u.pk, "body": m.body, "created": m.created.isoformat()} for m in qs[:200]])
    out = []
    for c in allowed.values():
        both = Message.objects.filter(Q(sender=u, recipient_id=c["id"]) | Q(sender_id=c["id"], recipient=u))
        last = both.order_by("-created").first()
        out.append({**c, "last": last.body[:70] if last else "", "last_at": last.created.isoformat() if last else "",
                    "unread": Message.objects.filter(sender_id=c["id"], recipient=u, read=False).count()})
    out.sort(key=lambda c: c["last_at"], reverse=True)
    return Response(out)


# ================================================================== password reset by admin / landlord / manager
def can_manage(actor, target):
    if target.pk == actor.pk or target.role == "admin": return False
    if actor.role == "admin": return True
    if target.role == "tenant" and actor.role in ("landlord", "manager"):
        return tenants_for(actor).filter(user=target).exists()
    if target.role == "manager" and actor.role == "landlord":
        return target.managed_properties.filter(owner=actor).exists()
    return False


@api_view(["POST"])
def reset_user_password(request, pk):
    """For people who cannot get the reset email: a temporary password is shown on screen (and emailed if possible)."""
    actor = request.user
    need(actor, "landlord", "manager", "admin"); need_scope(actor, "full")
    target = User.objects.filter(pk=pk).first()
    if not target or not can_manage(actor, target): raise Bad("You cannot reset this person's password.")
    pw = temp_password()
    target.set_password(pw); target.must_change_password = True; target.is_active = True; target.save()
    Token.objects.filter(user=target).delete()
    body = (f"Hello {target.name},\n\n{actor.name} has reset your Makazi Care password.\n\nSign in here: {settings.FRONTEND_URL}/authpage.html\n"
            f"Email: {target.email}\nTemporary password: {pw}\n\nYou will be asked to choose your own password when you sign in.\n\nMakazi Care")
    emailed, reason = (try_send("Your Makazi Care password was reset", body, target.email) if real_email() else (False, "email is not set up on the server yet"))
    audit(actor, "Reset password", target.name)
    return Response({"emailed": emailed, "reason": reason, "email": target.email, "name": target.name, "temp_password": pw, "login": f"{settings.FRONTEND_URL}/authpage.html"})


# ================================================================== edit / delete: properties, units, tenants
@api_view(["PATCH", "DELETE"])
def property_detail(request, pk):
    u = request.user; need(u, "landlord")
    p = Property.objects.filter(pk=pk, owner=u).first()
    if not p: raise Bad("Property not found.")
    if request.method == "DELETE":
        if Tenant.objects.filter(unit__property=p).exists(): raise Bad("Move out all tenants before deleting this property.")
        name = p.name; p.delete(); audit(u, "Deleted property", name)
        return Response({"detail": "Property deleted."})
    d = request.data
    for f in ("name", "location"):
        if f in d:
            v = (d[f] or "").strip()
            if not v: raise Bad(f"{f.title()} cannot be empty.")
            setattr(p, f, v)
    if d.get("category") in ("apartment", "house"): p.category = d["category"]
    if d.get("photo"): p.photo = save_photo(d["photo"])
    p.save(); audit(u, "Edited property", p.name)
    return Response(prop_dict(property_qs(u).get(pk=p.pk)))


@api_view(["POST"])
def property_add_units(request, pk):
    u = request.user; need(u, "landlord"); ensure_active(u)
    p = Property.objects.filter(pk=pk, owner=u).first()
    if not p: raise Bad("Property not found.")
    d = request.data
    count, price = int(d.get("count") or 0), num(d.get("price"), "price")
    if not 1 <= count <= 500 or not (d.get("type") or "").strip(): raise Bad("Enter a house type and a number of units between 1 and 500.")
    check_capacity(u, count)
    names = [x.strip()[:60] for x in str(d.get("names") or "").replace("\n", ",").split(",") if x.strip()][:count]
    taken = {x.name.lower() for x in p.units.all()}
    if len({n.lower() for n in names}) != len(names) or any(n.lower() in taken for n in names):
        raise Bad("A unit with one of those names already exists in this property. Each unit needs its own name.")
    taken |= {n.lower() for n in names}
    k, base = p.units.count(), ("H" if p.category == "house" else "U")
    for i in range(count):
        if i < len(names): nm = names[i]
        else:
            k += 1
            while f"{base}{k}".lower() in taken: k += 1
            nm = f"{base}{k}"; taken.add(nm.lower())
        Unit.objects.create(property=p, house_type=d["type"].strip(), rent=price, name=nm)
    audit(u, "Added units", f"{count} to {p.name}")
    return Response({"detail": f"{count} unit(s) added."}, status=201)


@api_view(["PATCH", "DELETE"])
def unit_detail(request, pk):
    u = request.user; need(u, "landlord")
    x = Unit.objects.filter(pk=pk, property__owner=u).first()
    if not x: raise Bad("Unit not found.")
    if request.method == "DELETE":
        if x.tenants.exists(): raise Bad("This unit has a tenant. Move them out first.")
        label = str(x); x.delete(); audit(u, "Deleted unit", label)
        return Response({"detail": "Unit deleted."})
    d = request.data
    if "rent" in d: x.rent = num(d["rent"], "rent")
    if (d.get("name") or "").strip():
        new = d["name"].strip()[:60]
        if x.property.units.exclude(pk=x.pk).filter(name__iexact=new).exists(): raise Bad(f"Another unit in this property is already called {new}.")
        x.name = new
    if "house_type" in d: x.house_type = (d["house_type"] or "")[:40]
    x.save(); audit(u, "Edited unit", str(x))
    n = RentCharge.objects.filter(tenant__unit=x, paid=0).update(amount=x.rent) if (d.get("apply_unpaid") and "rent" in d) else 0
    return Response({"detail": "Unit updated." + (f" {n} unpaid rent charge(s) now use the new rent." if n else " The new rent applies to rent charges you create from now on.")})


@api_view(["PATCH"])
def tenant_detail(request, pk):
    u = request.user; need(u, "landlord", "manager"); need_scope(u, "full")
    t = tenants_for(u).filter(pk=pk).first()
    if not t: raise Bad("Tenant not found.")
    d = request.data
    if (d.get("name") or "").strip(): t.user.name = d["name"].strip()
    if "phone" in d: t.user.phone = (d["phone"] or "")[:20]
    t.user.save()
    if d.get("unit") and int(d["unit"]) != (t.unit_id or 0):
        nu = Unit.objects.filter(pk=d["unit"], property__in=props_for(u)).first()
        if not nu: raise Bad("Choose a unit in your properties.")
        if nu.tenants.exists(): raise Bad("That unit is occupied.")
        t.unit = nu; t.save()
    audit(u, "Edited tenant", t.user.name)
    return Response({"detail": "Tenant updated."})


@api_view(["POST"])
def tenant_moveout(request, pk):
    u = request.user; need(u, "landlord", "manager"); need_scope(u, "full")
    t = tenants_for(u).filter(pk=pk).first()
    if not t: raise Bad("Tenant not found.")
    do_move_out(t, u)
    return Response({"detail": f"{t.user.name} has been moved out. Their payment history is kept."})


# ================================================================== record a cash / bank payment, statement, audit log
@api_view(["POST"])
def record_payment(request):
    u = request.user; need(u, "landlord", "manager"); need_scope(u, "full")
    d = request.data
    t = tenants_for(u).filter(pk=d.get("tenant") or 0).first()
    if not t: raise Bad("Choose a tenant.")
    amount = num(d.get("amount"))
    if amount <= 0: raise Bad("Enter the amount received.")
    method = {"cash": "cash", "bank transfer": "bank", "bank": "bank", "m-pesa": "mpesa", "mpesa": "mpesa", "card": "card"}.get((d.get("method") or "cash").strip().lower(), "other")
    paid_at = timezone.now()
    if d.get("date"): paid_at = timezone.make_aware(datetime.combine(day(d["date"], "date received"), time(12, 0)))
    receipt, left, first = "REC-" + uuid.uuid4().hex[:10].upper(), amount, None
    with transaction.atomic():
        for c in t.charges.select_for_update().order_by("year", "month"):
            if left <= 0: break
            take = min(left, c.outstanding)
            if take > 0:
                c.paid += take; c.save(); left -= take; first = first or c
        Payment.objects.create(tenant=t, charge=first, amount=amount, method=method, receipt=receipt, paid_at=paid_at)
    notify([t.user], "Payment recorded", f"KES {amount:,.0f} received ({method}). Receipt {receipt}", "tenantreceipts.html")
    audit(u, "Recorded payment", f"{t.user.name} · KES {amount:,.0f} · {receipt}")
    return Response({"receipt": receipt}, status=201)


@api_view(["GET"])
def tenant_statement(request):
    need(request.user, "tenant")
    t = Tenant.objects.filter(user=request.user).select_related("unit__property").first()
    ev = []
    if t:
        for c in t.charges.all(): ev.append({"date": c.due_date.isoformat(), "kind": "charge", "desc": f"Rent {calendar.month_name[c.month]} {c.year}", "debit": float(c.amount), "credit": 0.0})
        for p in t.payments.all(): ev.append({"date": p.paid_at.date().isoformat(), "kind": "payment", "desc": f"Payment {p.receipt} ({p.method})", "debit": 0.0, "credit": float(p.amount)})
    ev.sort(key=lambda e: (e["date"], e["kind"] != "charge"))
    bal = 0.0
    for e in ev:
        bal += e["debit"] - e["credit"]; e["balance"] = round(bal, 2)
    return Response({"tenant": request.user.name, "unit": t.unit.name if t and t.unit else "", "property": t.unit.property.name if t and t.unit else "",
                     "ref": t.payment_ref if t else "", "entries": ev, "balance": round(bal, 2)})


@api_view(["GET"])
def admin_audit(request):
    need(request.user, "admin")
    return Response([{"when": a.created.isoformat(), "who": a.actor_name, "action": a.action, "target": a.target} for a in AuditLog.objects.all()[:100]])


@api_view(["GET", "POST"])
def admin_email(request):
    """Admin: see whether email is set up, and send yourself a test message that reports the exact problem."""
    need(request.user, "admin")
    user = getattr(settings, "EMAIL_HOST_USER", "")
    info = {"configured": real_email(), "host": getattr(settings, "EMAIL_HOST", ""), "port": getattr(settings, "EMAIL_PORT", ""),
            "user": (user[:2] + "***" + user[user.find("@"):]) if "@" in user else (user[:2] + "***" if user else "(not set)"),
            "has_password": bool(getattr(settings, "EMAIL_HOST_PASSWORD", "")), "from": getattr(settings, "DEFAULT_FROM_EMAIL", ""), "frontend_url": settings.FRONTEND_URL}
    if request.method == "GET":
        return Response(info)
    if not real_email():
        return Response({**info, "ok": False, "reason": "Email is not set up. Add EMAIL_HOST_USER and EMAIL_HOST_PASSWORD to backend/.env, then restart the server."})
    ok, reason = try_send("Makazi Care test email", "If you can read this, email is working and tenants and managers will receive their login details.", request.user.email)
    return Response({**info, "ok": ok, "reason": reason, "sent_to": request.user.email})


@api_view(["GET"])
@permission_classes([AllowAny])
@authentication_classes([])
def api_overview(request):
    """A friendly page for /api/ so opening it in a browser shows that the backend is running."""
    return Response({"name": "Makazi Care API", "status": "running",
                     "open_the_website_at": f"{settings.FRONTEND_URL}/landingpage.html"})


# ================================================================== tenant "Pay rent": a prompt on the tenant's own phone
def rent_secret():
    import hashlib
    return hashlib.sha256(("rent:" + settings.SECRET_KEY).encode()).hexdigest()[:24]


def outstanding_total(t):
    return sum((c.outstanding for c in t.charges.all()), Decimal("0"))


def allocate(t, amount, receipt, method, phone=""):
    """Put money against the tenant's oldest unpaid rent first, and record the payment."""
    left, first = Decimal(amount), None
    with transaction.atomic():
        for c in t.charges.select_for_update().order_by("year", "month"):
            if left <= 0: break
            take = min(left, c.outstanding)
            if take > 0:
                c.paid += take; c.save(); left -= take; first = first or c
        return Payment.objects.create(tenant=t, charge=first, amount=Decimal(amount), method=method, receipt=receipt, payer_phone=(phone or "")[:20])


def finish_attempt(a, receipt, method):
    if a.status != "pending": return
    t = a.tenant
    if not Payment.objects.filter(receipt=receipt).exists():      # Safaricom may repeat a callback: never count twice
        allocate(t, a.amount, receipt, method, a.phone)
    a.status, a.receipt = "paid", receipt
    a.save()
    notify([t.user], "Rent payment received", f"KES {a.amount:,.0f} · receipt {receipt}", "tenantreceipts.html")
    for st in staff_of(t):
        notify([st], f"{t.user.name} paid rent", f"KES {a.amount:,.0f} · {t.unit.name if t.unit else ''}", "paymentreport.html" if st.role == "landlord" else "pmpaymentreport.html")


@api_view(["POST"])
def rent_pay(request):
    need(request.user, "tenant")
    t = Tenant.objects.filter(user=request.user).select_related("unit__property__owner").first()
    if not t or not t.unit: raise Bad("You are not assigned to a unit yet, so there is no rent to pay.")
    d = request.data
    phone = msisdn(d.get("phone"))                                # the tenant types the number that should get the prompt
    amount = num(d.get("amount") or outstanding_total(t), "amount")
    if amount < 1: raise Bad("There is no rent due right now. Enter an amount of at least KES 1 to pay in advance.")
    if amount > 150000: raise Bad("M-Pesa allows up to KES 150,000 per payment. Please pay in parts.")
    owner = t.unit.property.owner
    ps = PaymentSettings.objects.filter(landlord=owner).first()
    test = cfg("RENT_PAY_MODE", "live") == "test"
    payee = f"{owner.name} (Till {ps.shortcode})" if ps and ps.shortcode else owner.name
    if test:                                                      # simulated prompt, no real money: for testing and demos
        a = RentAttempt.objects.create(tenant=t, amount=amount, phone=phone, mode="test")
        return Response({"id": a.id, "mode": "test", "amount": float(amount), "phone": phone, "payee": payee}, status=201)
    if not (ps and ps.shortcode): no_prompt(ps, "the landlord has not saved a Till number")
    if not settings.PUBLIC_API_ORIGIN.startswith("https://"): no_prompt(ps, "PUBLIC_API_ORIGIN is not a public https address")
    if settings.MPESA_ENV == "sandbox":                           # the sandbox only works with Safaricom's own test shortcode
        if not (cfg("MPESA_SHORTCODE", "") and cfg("MPESA_PASSKEY", "")): no_prompt(ps, "sandbox MPESA_SHORTCODE / MPESA_PASSKEY are missing")
        kw = dict(shortcode=settings.MPESA_SHORTCODE, passkey=settings.MPESA_PASSKEY, kind="paybill")
    else:
        own = bool(ps.consumer_key and ps.consumer_secret and ps.passkey)
        shared = bool(cfg("RENT_USE_PLATFORM_KEYS", False) and settings.MPESA_CONSUMER_KEY and settings.MPESA_CONSUMER_SECRET and cfg("MPESA_PASSKEY", ""))
        if not (own or shared): no_prompt(ps, "no Daraja keys are saved for this landlord's Till")
        kw = dict(shortcode=ps.store_number or ps.shortcode, party_b=ps.shortcode, kind="till", passkey=ps.passkey if own else settings.MPESA_PASSKEY,
                  key=ps.consumer_key if own else None, secret=ps.consumer_secret if own else None)
    a = RentAttempt.objects.create(tenant=t, amount=amount, phone=phone, mode="live")
    try:
        res = daraja.stk_push(phone, amount, t.payment_ref, "Rent", f"{settings.PUBLIC_API_ORIGIN}/api/pay/rent/{rent_secret()}/", **kw)
    except daraja.DarajaError as e:
        a.status, a.failure = "failed", str(e)[:120]; a.save()
        raise Bad(str(e))
    a.checkout_request_id = res.get("CheckoutRequestID", "")
    if not a.checkout_request_id:
        a.status, a.failure = "failed", str(res.get("errorMessage") or res.get("ResponseDescription") or "Safaricom did not accept the request")[:120]; a.save()
        raise Bad(a.failure)
    a.save()
    return Response({"id": a.id, "mode": "live", "sandbox": settings.MPESA_ENV == "sandbox", "amount": float(amount), "phone": phone, "payee": payee}, status=201)


@api_view(["GET"])
def rent_pay_status(request, pk):
    need(request.user, "tenant")
    a = RentAttempt.objects.filter(pk=pk, tenant__user=request.user).first()
    if not a: raise Bad("Payment not found.")
    return Response({"status": a.status, "failure": a.failure, "receipt": a.receipt})


@api_view(["POST"])
def rent_pay_confirm(request, pk):
    """Test mode only: stands in for the tenant entering their PIN on the phone."""
    need(request.user, "tenant")
    a = RentAttempt.objects.filter(pk=pk, tenant__user=request.user).first()
    if not a or a.mode != "test": raise Bad("Payment not found.")
    if a.status == "pending":
        if request.data.get("approve"): finish_attempt(a, "TEST" + uuid.uuid4().hex[:8].upper(), "test")
        else:
            a.status, a.failure = "failed", "You cancelled the payment."; a.save()
    return Response({"status": a.status, "failure": a.failure, "receipt": a.receipt})


@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
def rent_callback(request, secret):
    """Safaricom reports whether the tenant approved the prompt."""
    if secret != rent_secret(): return Response({"detail": "Not found"}, status=404)
    cb = (request.data.get("Body") or {}).get("stkCallback") or {}
    a = RentAttempt.objects.filter(checkout_request_id=cb.get("CheckoutRequestID") or "-").first()
    if a and a.status == "pending":
        if cb.get("ResultCode") == 0:
            items = {i.get("Name"): i.get("Value") for i in (cb.get("CallbackMetadata") or {}).get("Item", [])}
            finish_attempt(a, str(items.get("MpesaReceiptNumber") or "") [:30] or "MP" + uuid.uuid4().hex[:8].upper(), "mpesa")
        else:
            a.status, a.failure = "failed", str(cb.get("ResultDesc", ""))[:120]; a.save()
    return Response({"ResultCode": 0, "ResultDesc": "Accepted"})


def match_by_phone(landlord, raw):
    """Till payments carry no account number, so match the payer's phone to a tenant (plain or SHA-256 hashed number)."""
    import hashlib
    raw = str(raw or "").strip().lower()
    if not raw: return None
    for t in Tenant.objects.filter(unit__property__owner=landlord).select_related("user"):
        ph = re.sub(r"\D", "", t.user.phone or "")
        if len(ph) == 10 and ph.startswith("0"): ph = "254" + ph[1:]
        elif len(ph) == 9: ph = "254" + ph
        if len(ph) == 12 and (raw.endswith(ph[-9:]) or hashlib.sha256(ph.encode()).hexdigest() == raw):
            return t
    return None


# ================================================================== landlord: edit rent charges per unit
@api_view(["PATCH", "DELETE"])
def charge_detail(request, pk):
    u = request.user; need(u, "landlord")
    c = RentCharge.objects.filter(pk=pk, tenant__unit__property__owner=u).select_related("tenant__user", "tenant__unit").first()
    if not c: raise Bad("Rent charge not found.")
    label = f"{c.tenant.user.name} · {calendar.month_name[c.month]} {c.year}"
    if request.method == "DELETE":
        if c.paid > 0: raise Bad("This charge already has a payment, so it cannot be deleted. Reduce the amount instead.")
        c.delete(); audit(u, "Deleted rent charge", label)
        return Response({"detail": "Rent charge deleted."})
    d = request.data
    if "amount" in d:
        amt = num(d["amount"], "amount")
        if amt < c.paid: raise Bad(f"KES {c.paid:,.0f} has already been paid on this charge, so the amount cannot be lower than that.")
        c.amount = amt
    if d.get("due_date"):
        c.due_date = day(d["due_date"], "due date"); c.reminded_at = None
    c.save()
    notify([c.tenant.user], f"Your rent for {calendar.month_name[c.month]} {c.year} was updated", f"Amount KES {c.amount:,.0f}, due {c.due_date:%d %b %Y}", "tenantpaypage.html")
    audit(u, "Edited rent charge", f"{label} · KES {c.amount:,.0f}")
    return Response({"detail": "Rent charge updated and the tenant was told."})


@api_view(["POST"])
def charge_create(request):
    u = request.user; need(u, "landlord"); ensure_active(u)
    d = request.data
    t = tenants_for(u).filter(pk=d.get("tenant") or 0, unit__isnull=False).select_related("unit", "user").first()
    if not t: raise Bad("Tenant not found.")
    month, year = int(d.get("month") or 0), int(d.get("year") or 0)
    if not 1 <= month <= 12: raise Bad("Month must be 1 to 12.")
    amount, due = num(d.get("amount") or t.unit.rent, "amount"), day(d.get("due_date"), "due date")
    c, made = RentCharge.objects.get_or_create(tenant=t, month=month, year=year, defaults={"due_date": due, "amount": amount})
    if not made: raise Bad("This tenant already has a rent charge for that month. Edit it instead.")
    notify([t.user], f"Rent for {calendar.month_name[month]} {year}", f"KES {amount:,.0f}, due {due:%d %b %Y}", "tenantpaypage.html")
    audit(u, "Created rent charge", f"{t.user.name} · {calendar.month_name[month]} {year}")
    return Response({"id": c.id}, status=201)


# ================================================================== managers: terminate, ask to manage, assign
@api_view(["POST"])
def manager_terminate(request, pk):
    u = request.user; need(u, "landlord")
    m = User.objects.filter(pk=pk, role="manager").first()
    props = list(Property.objects.filter(owner=u, managers=m)) if m else []
    if not props: raise Bad("That manager is not assigned to any of your properties.")
    ids = [int(i) for i in (request.data.get("properties") or [])]
    if ids: props = [p for p in props if p.pk in ids]
    if not props: raise Bad("Choose at least one property.")
    for p in props: p.managers.remove(m)
    names, reason = ", ".join(p.name for p in props), (request.data.get("reason") or "").strip()[:300]
    body = f"{u.name} has ended your management of {names}." + (f" Reason: {reason}" if reason else "")
    notify([m], f"Your management of {names} has ended", body, "findapartments.html")
    if real_email(): try_send("Your management of a property has ended", f"Hello {m.name},\n\n{body}\n\nMakazi Care", m.email)
    audit(u, "Terminated manager", f"{m.name} · {names}")
    return Response({"detail": f"{m.name} no longer manages {names}, and has been told."})


@api_view(["GET", "POST"])
def manager_requests(request):
    u = request.user
    if request.method == "POST":
        need(u, "manager")
        p = Property.objects.filter(pk=request.data.get("property")).prefetch_related("managers").first()
        if not p: raise Bad("Apartment not found.")
        if p.managers.exists(): raise Bad("This apartment already has a manager.")
        if ManagerRequest.objects.filter(manager=u, property=p, status="pending").exists(): raise Bad("You have already asked to manage this apartment.")
        r = ManagerRequest.objects.create(manager=u, property=p, message=(request.data.get("message") or "")[:500])
        notify([p.owner], f"{u.name} would like to manage {p.name}", u.headline or "Open Property managers to review their profile.", "propertymanagerlist.html")
        audit(u, "Asked to manage", p.name)
        return Response({"id": r.id}, status=201)
    if u.role == "landlord":
        return Response([{"id": r.id, "manager": r.manager.name, "manager_id": r.manager_id, "email": r.manager.email, "phone": r.manager.phone,
                          "headline": r.manager.headline, "bio": r.manager.bio, "experience": r.manager.experience_years, "areas": r.manager.service_areas,
                          "skills": r.manager.skills, "property": r.property.name, "property_id": r.property_id, "message": r.message, "created": r.created.isoformat()}
                         for r in ManagerRequest.objects.filter(property__owner=u, status="pending").select_related("manager", "property")])
    need(u, "manager")
    return Response([{"property_id": r.property_id, "status": r.status} for r in u.management_requests.all()])


@api_view(["PATCH"])
def manager_request_decide(request, pk):
    u = request.user; need(u, "landlord")
    r = ManagerRequest.objects.filter(pk=pk, property__owner=u, status="pending").select_related("manager", "property").first()
    if not r: raise Bad("Request not found.")
    st = request.data.get("status")
    if st not in ("approved", "declined"): raise Bad("Invalid decision.")
    r.status = st; r.save()
    if st == "approved":
        r.property.managers.add(r.manager)
        notify([r.manager], f"You now manage {r.property.name}", f"{u.name} approved your request.", "propertymanager.html")
    else:
        notify([r.manager], f"Your request for {r.property.name} was declined", f"{u.name} chose not to go ahead right now.", "findapartments.html")
    audit(u, f"Manager request {st}", f"{r.manager.name} · {r.property.name}")
    return Response({"detail": f"Request {st}. {r.manager.name} has been told."})


@api_view(["POST"])
def manager_assign(request):
    """Landlord picks a manager who listed themselves and adds them to one of the landlord's properties."""
    u = request.user; need(u, "landlord"); ensure_active(u)
    m = User.objects.filter(pk=request.data.get("manager"), role="manager", is_active=True, listed=True).first()
    p = Property.objects.filter(pk=request.data.get("property"), owner=u).first()
    if not m or not p: raise Bad("Choose a listed manager and one of your properties.")
    if p.managers.filter(pk=m.pk).exists(): raise Bad(f"{m.name} already manages {p.name}.")
    p.managers.add(m)
    ManagerRequest.objects.filter(manager=m, property=p, status="pending").update(status="approved")
    notify([m], f"You were added to {p.name}", f"{u.name} chose you as a property manager.", "propertymanager.html")
    audit(u, "Assigned manager", f"{m.name} · {p.name}")
    return Response({"detail": f"{m.name} now manages {p.name} and has been told."})


def live_checks(ps):
    """A plain-English checklist of what real phone prompts still need."""
    own = bool(ps.consumer_key and ps.consumer_secret and ps.passkey)
    shared = bool(cfg("RENT_USE_PLATFORM_KEYS", False) and settings.MPESA_CONSUMER_KEY and settings.MPESA_CONSUMER_SECRET and cfg("MPESA_PASSKEY", ""))
    return [
        {"ok": cfg("RENT_PAY_MODE", "live") == "live", "text": "Live mode is switched on (RENT_PAY_MODE=live in backend/.env)"},
        {"ok": bool(ps.shortcode), "text": "Your Till number is saved below"},
        {"ok": settings.MPESA_ENV == "production", "text": "Safaricom production is selected (MPESA_ENV=production). The sandbox never sends a prompt to a real phone"},
        {"ok": own or shared, "text": "Your Daraja Consumer Key, Secret and Passkey are saved below (or RENT_USE_PLATFORM_KEYS=1 with your keys in .env)"},
        {"ok": settings.PUBLIC_API_ORIGIN.startswith("https://"), "text": "A public HTTPS address is set (PUBLIC_API_ORIGIN) so Safaricom can confirm each payment"},
    ]


def no_prompt(ps, why):
    """Live prompts are not ready: tell the tenant plainly (and where to pay instead), tell the server log the real reason."""
    logging.getLogger(__name__).warning("Phone prompt not sent: %s", why)
    where = f" You can pay your rent directly to Till {ps.shortcode} (Lipa na M-Pesa, then Buy Goods and Services)." if ps and ps.shortcode else ""
    raise Bad("Phone prompts are not available yet because payments are still being set up." + where)
