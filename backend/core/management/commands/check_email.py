import smtplib
import ssl

from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Checks the email settings one step at a time and sends a test message. Usage: python manage.py check_email you@example.com"

    def add_arguments(self, parser):
        parser.add_argument("to", nargs="?", help="Where to send the test (default: the sending address itself)")

    def handle(self, *args, **opts):
        ok = lambda m: self.stdout.write(self.style.SUCCESS("  OK    " + m))
        bad = lambda m: self.stdout.write(self.style.ERROR("  FAIL  " + m))
        user, pw = getattr(settings, "EMAIL_HOST_USER", ""), getattr(settings, "EMAIL_HOST_PASSWORD", "")
        host, port = getattr(settings, "EMAIL_HOST", "smtp.gmail.com"), int(getattr(settings, "EMAIL_PORT", 587))
        self.stdout.write(f"Email backend: {settings.EMAIL_BACKEND}")
        if not user:
            return bad("EMAIL_HOST_USER is empty. Add it to backend/.env (no spaces, no quotes), save, and run this again.")
        ok(f"EMAIL_HOST_USER = {user}")
        if not pw:
            return bad("EMAIL_HOST_PASSWORD is empty. Add your app password / SMTP key to backend/.env and run this again.")
        ok(f"EMAIL_HOST_PASSWORD is set ({len(pw)} characters)")
        if "smtp" not in settings.EMAIL_BACKEND.lower():
            return bad("The email backend is not SMTP. Add the email block to backend/makazi/settings.py (see the guide) and restart.")
        try:
            srv = smtplib.SMTP(host, port, timeout=20)
            srv.ehlo(); srv.starttls(context=ssl.create_default_context()); srv.ehlo()
            ok(f"Connected securely to {host}:{port}")
        except Exception as e:
            return bad(f"Could not connect to {host}:{port} ({e}). Check the internet connection, and that antivirus/firewall is not blocking port {port}.")
        try:
            srv.login(user, pw)
            ok("The email server accepted the login")
        except smtplib.SMTPAuthenticationError as e:
            srv.quit()
            return bad(f"The email server rejected the login ({e.smtp_code}). Gmail: use a 16-letter APP PASSWORD (2-Step Verification must be on), not your normal password. "
                       "Brevo: use the SMTP login and SMTP key shown in its dashboard, not your API key.")
        to = opts.get("to") or user
        sender = getattr(settings, "DEFAULT_FROM_EMAIL", user)
        try:
            srv.sendmail(user, [to], f"Subject: Makazi Care test\r\nFrom: {sender}\r\nTo: {to}\r\n\r\nEmail is working.")
            ok(f"Test email sent to {to}. Check the inbox and the spam folder.")
        except smtplib.SMTPSenderRefused:
            bad("The sender address was refused. EMAIL_HOST_USER (or DEFAULT_FROM_EMAIL) must be an address the provider has verified.")
        except Exception as e:
            bad(f"Sending failed: {e}")
        finally:
            try: srv.quit()
            except Exception: pass