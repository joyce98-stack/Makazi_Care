"""Remind tenants that rent is almost due: in-app alert + email + SMS (if set up).
Run daily with:  python manage.py send_reminders   (or use the button on the admin page)"""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from . import sms
from .models import PaymentSettings, RentCharge


def send_due_reminders():
    from .views import notify, real_email, try_send        # imported here to avoid a circular import
    days = int(getattr(settings, "REMINDER_DAYS", 3))
    today, sent, failed, texts, alerts = timezone.localdate(), 0, 0, 0, 0
    charges = RentCharge.objects.filter(reminded_at__isnull=True, due_date__gte=today, due_date__lte=today + timedelta(days=days)) \
        .select_related("tenant__user", "tenant__unit__property__owner")
    for c in charges:
        t = c.tenant
        if c.outstanding <= 0 or not t.unit:
            continue
        ps = PaymentSettings.objects.filter(landlord=t.unit.property.owner).first()
        left = (c.due_date - today).days
        when = "today" if left == 0 else f"in {left} day{'s' if left != 1 else ''}"
        how = []
        if ps and ps.shortcode:
            how.append(f"  M-Pesa Till number {ps.shortcode} (Lipa na M-Pesa, then Buy Goods and Services), or press Pay rent in Makazi Care")
        if ps and ps.bank_name:
            how.append(f"  Bank: {ps.bank_name}, {ps.bank_account_name}, account {ps.bank_account_number}, reference {t.payment_ref}")
        notify([t.user], f"Rent due {when}", f"KES {c.outstanding:,.0f} for {t.unit.name}, due {c.due_date:%d %b %Y}", "tenantpaypage.html")
        alerts += 1
        if t.user.email and real_email():
            body = (f"Hello {t.user.name},\n\nA friendly reminder: your rent of KES {c.outstanding:,.0f} for {t.unit.name} at {t.unit.property.name} "
                    f"is due {when} ({c.due_date:%d %b %Y}).\n\n" + ("You can pay with:\n" + "\n".join(how) + "\n\n" if how else "")
                    + f"Sign in to Makazi Care to see your balance and receipts: {settings.FRONTEND_URL}/authpage.html\n\nMakazi Care")
            ok, _ = try_send(f"Rent due {when}: {t.unit.name}", body, t.user.email)
            sent, failed = sent + ok, failed + (not ok)
        if sms.enabled() and t.user.phone:
            texts += sms.send_sms(t.user.phone, f"Makazi Care: rent of KES {c.outstanding:,.0f} for {t.unit.name} is due {when} ({c.due_date:%d %b})."
                                  + (f" Pay via Till {ps.shortcode} or press Pay rent in Makazi Care." if ps and ps.shortcode else ""))
        c.reminded_at = timezone.now(); c.save(update_fields=["reminded_at"])
    return {"sent": sent, "failed": failed, "sms": texts, "alerts": alerts}