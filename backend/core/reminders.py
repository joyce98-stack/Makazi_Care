"""Email tenants whose rent is almost due. Run daily with: python manage.py send_reminders"""
import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from .models import PaymentSettings, RentCharge


def send_due_reminders():
    days = int(getattr(settings, "REMINDER_DAYS", 3))
    today, sent, failed = timezone.localdate(), 0, 0
    charges = RentCharge.objects.filter(reminded_at__isnull=True, due_date__gte=today, due_date__lte=today + timedelta(days=days)) \
        .select_related("tenant__user", "tenant__unit__property__owner")
    for c in charges:
        t = c.tenant
        if c.outstanding <= 0 or not t.unit or not t.user.email:
            continue
        ps = PaymentSettings.objects.filter(landlord=t.unit.property.owner).first()
        left = (c.due_date - today).days
        when = "today" if left == 0 else f"in {left} day{'s' if left != 1 else ''}"
        how = []
        if ps and ps.shortcode:
            how.append(f"  M-Pesa PayBill {ps.shortcode}, account number {t.payment_ref}")
        if ps and ps.bank_name:
            how.append(f"  Bank: {ps.bank_name}, {ps.bank_account_name}, account {ps.bank_account_number}, reference {t.payment_ref}")
        body = (f"Hello {t.user.name},\n\nA friendly reminder: your rent of KES {c.outstanding:,.0f} for {t.unit.name} at {t.unit.property.name} "
                f"is due {when} ({c.due_date:%d %b %Y}).\n\n" + ("You can pay with:\n" + "\n".join(how) + "\n\n" if how else "")
                + f"Sign in to Makazi Care to see your balance and receipts: {settings.FRONTEND_URL}/authpage.html\n\nMakazi Care")
        try:
            send_mail(f"Rent due {when}: {t.unit.name}", body, None, [t.user.email])
            c.reminded_at = timezone.now(); c.save(update_fields=["reminded_at"]); sent += 1
        except Exception:
            logging.getLogger(__name__).exception("Rent reminder failed for %s", t.user.email); failed += 1
    return {"sent": sent, "failed": failed}
