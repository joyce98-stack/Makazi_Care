from django.urls import path
from . import views as v

urlpatterns = [
    path("", v.api_overview),
    path("auth/login/", v.login), path("auth/me/", v.me), path("auth/forgot/", v.forgot), path("auth/reset/", v.reset), path("auth/change-password/", v.change_password),
    path("notifications/", v.notifications), path("notifications/read/", v.notifications_read), path("contacts/", v.contacts), path("messages/", v.messages),
    path("users/<int:pk>/reset-password/", v.reset_user_password),
    path("properties/<int:pk>/", v.property_detail), path("properties/<int:pk>/units/", v.property_add_units), path("units/<int:pk>/", v.unit_detail),
    path("tenants/<int:pk>/", v.tenant_detail), path("tenants/<int:pk>/move-out/", v.tenant_moveout),
    path("payments/record/", v.record_payment), path("tenant/statement/", v.tenant_statement), path("admin/audit/", v.admin_audit), path("admin/email/", v.admin_email), path("tenants/<int:pk>/resend/", v.tenant_resend),
    path("auth/register/landlord/", v.register_landlord), path("auth/register/manager/", v.register_manager),
    path("auth/register/admin/", v.register_admin), path("admin/admins/", v.create_admin), path("admin/overview/", v.admin_overview), path("admin/send-reminders/", v.admin_send_reminders),
    path("properties/", v.properties), path("tenants/", v.tenants), path("tenant/home/", v.tenant_home), path("tenant/receipts/", v.tenant_receipts),
    path("invites/", v.invites), path("invites/<int:pk>/", v.invite_action), path("invites/<str:token>/", v.invite_detail),
    path("managers/", v.managers), path("manager-directory/", v.manager_directory), path("marketplace/", v.marketplace), path("manager/profile/", v.manager_profile),
    path("payment-settings/", v.payment_settings),
    path("subscription/", v.subscription), path("subscription/pay/", v.subscription_pay), path("subscription/payments/<int:pk>/", v.subscription_payment),
    path("pay/subscription/<str:secret>/", v.subscription_callback), path("charges/generate/", v.generate_charges),
    path("pay/c2b/<str:token>/validation/", v.c2b_validation), path("pay/c2b/<str:token>/confirmation/", v.c2b_confirmation),
    path("payment-settings/register-urls/", v.register_c2b_urls), path("payment-settings/simulate/", v.simulate_payment),
    path("reports/payments/", v.payment_report), path("dashboard/", v.dashboard),
    path("extensions/", v.extensions), path("extensions/<int:pk>/", v.extension_decide),
    path("relocations/", v.relocations), path("relocations/<int:pk>/", v.relocation_decide),
    path("maintenance/", v.maintenance), path("maintenance/<int:pk>/", v.maintenance_update),
]