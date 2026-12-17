import uuid
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone


def new_token():
    return uuid.uuid4().hex


def new_ref():
    return "MC" + uuid.uuid4().hex[:6].upper()


def in_a_week():
    return timezone.now() + timedelta(days=7)


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra):
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        user.set_password(password)
        user.save()
        return user

    def create_superuser(self, email, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True, role="admin")
        return self.create_user(email, password, **extra)


class User(AbstractUser):
    ROLES = [("landlord", "Landlord"), ("manager", "Property manager"), ("tenant", "Tenant"), ("admin", "System admin")]
    username = None
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=120)
    role = models.CharField(max_length=10, choices=ROLES, default="landlord")
    phone = models.CharField(max_length=20, blank=True)
    # property-manager marketplace listing
    headline = models.CharField(max_length=100, blank=True)
    bio = models.TextField(blank=True)
    experience_years = models.PositiveIntegerField(default=0)
    service_areas = models.CharField(max_length=200, blank=True)
    skills = models.JSONField(default=list, blank=True)
    property_types = models.JSONField(default=list, blank=True)
    listed = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=False)
    manager_scope = models.CharField(max_length=12, default="full")     # full / maintenance / inspections (property managers)    # True while they still use the temporary password

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]
    objects = UserManager()

    def __str__(self): return self.name or self.email


class Property(models.Model):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="properties")
    managers = models.ManyToManyField(User, blank=True, related_name="managed_properties")
    name = models.CharField(max_length=120)
    location = models.CharField(max_length=160)
    category = models.CharField(max_length=20, default="apartment")
    photo = models.TextField(blank=True)          # URL or small data-URL

    def __str__(self): return self.name


class Unit(models.Model):
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="units")
    name = models.CharField(max_length=60)
    house_type = models.CharField(max_length=40, blank=True)
    rent = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self): return f"{self.property.name} - {self.name}"


class Tenant(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="tenant")
    unit = models.ForeignKey(Unit, null=True, blank=True, on_delete=models.SET_NULL, related_name="tenants")
    move_in = models.DateField(default=timezone.localdate)
    payment_ref = models.CharField(max_length=12, unique=True, default=new_ref)
    moved_out = models.DateField(null=True, blank=True)

    def __str__(self): return self.user.name


class Invite(models.Model):
    invited_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="invites")
    role = models.CharField(max_length=10)
    name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    unit = models.ForeignKey(Unit, null=True, blank=True, on_delete=models.CASCADE)
    properties = models.ManyToManyField(Property, blank=True)
    scope = models.CharField(max_length=20, default="full")
    token = models.CharField(max_length=32, unique=True, default=new_token)
    accepted = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)
    expires = models.DateTimeField(default=in_a_week)


class PaymentSettings(models.Model):
    landlord = models.OneToOneField(User, on_delete=models.CASCADE, related_name="payment_settings")
    shortcode = models.CharField(max_length=10, blank=True)           # the landlord's Till number
    bank_name = models.CharField(max_length=80, blank=True)
    bank_account_name = models.CharField(max_length=120, blank=True)
    bank_account_number = models.CharField(max_length=40, blank=True)
    callback_token = models.CharField(max_length=32, default=new_token)
    kind = models.CharField(max_length=7, default="till")
    consumer_key = models.CharField(max_length=200, blank=True)       # optional: the landlord's own Daraja app (for phone prompts)
    consumer_secret = models.CharField(max_length=200, blank=True)
    passkey = models.CharField(max_length=250, blank=True)
    store_number = models.CharField(max_length=10, blank=True)       # head office / store number of the Till (used by phone prompts)


class RentCharge(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="charges")
    month = models.PositiveSmallIntegerField()
    year = models.PositiveSmallIntegerField()
    due_date = models.DateField()
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    paid = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    reminded_at = models.DateTimeField(null=True, blank=True)     # set when the "rent due soon" email has gone out

    class Meta:
        unique_together = ("tenant", "month", "year")
        ordering = ["year", "month"]

    @property
    def outstanding(self): return self.amount - self.paid
    @property
    def overdue(self): return self.outstanding > 0 and self.due_date < timezone.localdate()


class Payment(models.Model):
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="payments")
    charge = models.ForeignKey(RentCharge, null=True, blank=True, on_delete=models.SET_NULL, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=10, default="paybill")
    receipt = models.CharField(max_length=30, unique=True)       # M-Pesa TransID
    payer_phone = models.CharField(max_length=20, blank=True)
    paid_at = models.DateTimeField(default=timezone.now)

    class Meta: ordering = ["-paid_at"]


class ExtensionRequest(models.Model):
    STATUS = [("pending", "Pending"), ("approved", "Approved"), ("denied", "Denied")]
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="extensions")
    charge = models.ForeignKey(RentCharge, null=True, blank=True, on_delete=models.SET_NULL)
    new_due_date = models.DateField()
    extra_days = models.PositiveIntegerField()
    plan = models.CharField(max_length=10, default="full")
    reason = models.CharField(max_length=60, blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default="pending")
    created = models.DateTimeField(auto_now_add=True)

    class Meta: ordering = ["-created"]


class RelocationRequest(models.Model):
    STATUS = ExtensionRequest.STATUS
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="relocations")
    move_type = models.CharField(max_length=20)
    move_date = models.DateField()
    new_unit = models.ForeignKey(Unit, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default="pending")
    created = models.DateTimeField(auto_now_add=True)

    class Meta: ordering = ["-created"]


class MaintenanceRequest(models.Model):
    STATUS = [("new", "Needs review"), ("scheduled", "Scheduled"), ("in_progress", "In progress"), ("resolved", "Resolved")]
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="requests")
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=30, blank=True)
    urgency = models.CharField(max_length=20, blank=True)
    access_ok = models.BooleanField(default=False)
    phone = models.CharField(max_length=20, blank=True)
    preferred_date = models.CharField(max_length=20, blank=True)
    preferred_slot = models.CharField(max_length=30, blank=True)
    status = models.CharField(max_length=12, choices=STATUS, default="new")
    visit_date = models.DateField(null=True, blank=True)
    visit_slot = models.CharField(max_length=30, blank=True)
    manager_note = models.TextField(blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta: ordering = ["-created"]
    @property
    def code(self): return f"M-{2000 + self.pk}"


class Subscription(models.Model):
    """A landlord's access to the platform: a free trial first, then paid periods."""
    landlord = models.OneToOneField(User, on_delete=models.CASCADE, related_name="subscription")
    trial_ends = models.DateTimeField()
    paid_until = models.DateTimeField(null=True, blank=True)
    covered_units = models.PositiveIntegerField(default=0)       # how many units the paid plan covers


class SubscriptionPayment(models.Model):
    STATUS = [("pending", "Pending"), ("paid", "Paid"), ("failed", "Failed")]
    landlord = models.ForeignKey(User, on_delete=models.CASCADE, related_name="subscription_payments")
    kind = models.CharField(max_length=8, default="renewal")      # "renewal" or "topup"
    months = models.PositiveSmallIntegerField()                    # 0 for a top-up
    units = models.PositiveIntegerField(default=0)                 # units billed (renewal) or added (top-up)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    phone = models.CharField(max_length=15)
    checkout_request_id = models.CharField(max_length=80, blank=True, db_index=True)
    receipt = models.CharField(max_length=30, blank=True)
    status = models.CharField(max_length=8, choices=STATUS, default="pending")
    failure = models.CharField(max_length=120, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta: ordering = ["-created"]


class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField(max_length=160)
    body = models.TextField(blank=True)
    link = models.CharField(max_length=120, blank=True)
    read = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta: ordering = ["-created"]


class Message(models.Model):
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sent_messages")
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="received_messages")
    body = models.TextField()
    read = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta: ordering = ["created"]


class AuditLog(models.Model):
    actor = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    actor_name = models.CharField(max_length=120, blank=True)
    action = models.CharField(max_length=80)
    target = models.CharField(max_length=200, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta: ordering = ["-created"]


class RentAttempt(models.Model):
    """One 'Pay rent' press: the prompt sent to the tenant's phone and how it ended."""
    STATUS = [("pending", "Pending"), ("paid", "Paid"), ("failed", "Failed")]
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name="attempts")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    phone = models.CharField(max_length=15)
    mode = models.CharField(max_length=5, default="test")            # "test" (simulated) or "live" (real M-Pesa prompt)
    checkout_request_id = models.CharField(max_length=80, blank=True, db_index=True)
    receipt = models.CharField(max_length=30, blank=True)
    status = models.CharField(max_length=8, choices=STATUS, default="pending")
    failure = models.CharField(max_length=120, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta: ordering = ["-created"]


class ManagerRequest(models.Model):
    """A property manager asking to manage an apartment that has no manager."""
    STATUS = [("pending", "Pending"), ("approved", "Approved"), ("declined", "Declined")]
    manager = models.ForeignKey(User, on_delete=models.CASCADE, related_name="management_requests")
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="manager_requests")
    message = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default="pending")
    created = models.DateTimeField(auto_now_add=True)

    class Meta: ordering = ["-created"]