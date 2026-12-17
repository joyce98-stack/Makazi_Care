from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from . import models as m


@admin.register(m.User)
class MakaziUserAdmin(UserAdmin):
    ordering = ("email",)
    list_display = ("email", "name", "role")
    fieldsets = ((None, {"fields": ("email", "password")}), ("Profile", {"fields": ("name", "role", "phone", "listed")}),
                 ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser")}))
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "name", "role", "password1", "password2")}),)
    search_fields = ("email", "name")


admin.site.register([m.Property, m.Unit, m.Tenant, m.Invite, m.PaymentSettings, m.RentCharge, m.Payment,
                     m.ExtensionRequest, m.RelocationRequest, m.MaintenanceRequest, m.Subscription, m.SubscriptionPayment, m.Notification, m.Message, m.AuditLog, m.RentAttempt, m.ManagerRequest])