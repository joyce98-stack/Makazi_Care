from django.core.management.base import BaseCommand

from core.reminders import send_due_reminders


class Command(BaseCommand):
    help = "Email tenants whose rent is almost due (run once a day)."

    def handle(self, *args, **options):
        r = send_due_reminders()
        self.stdout.write(f"Alerts: {r['alerts']}, emails sent: {r['sent']}, emails failed: {r['failed']}, SMS sent: {r['sms']}")