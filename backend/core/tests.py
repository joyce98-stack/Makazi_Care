"""Run with:  python manage.py test
These protect the things that must never break: who can see what, and where payments go."""
from datetime import timedelta
from decimal import Decimal

from unittest.mock import patch

from django.test import override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import *


class Base(APITestCase):
    def setUp(self):
        mk = lambda email, name, role, **kw: User.objects.create_user(email, "Passw0rd-long-1", name=name, role=role, **kw)
        self.landlord, self.other = mk("l@x.com", "Lando", "landlord"), mk("o@x.com", "Other", "landlord")
        self.manager = mk("m@x.com", "Mana", "manager")
        self.prop = Property.objects.create(owner=self.landlord, name="HW", location="Nairobi")
        self.prop.managers.add(self.manager)
        self.unit = Unit.objects.create(property=self.prop, name="U1", house_type="1 Bedroom", rent=Decimal("10000"))
        self.tenant = Tenant.objects.create(user=mk("t@x.com", "Tina", "tenant"), unit=self.unit)
        self.ps = PaymentSettings.objects.create(landlord=self.landlord, shortcode="123456")

    def login(self, user):
        self.client.credentials(HTTP_AUTHORIZATION="Token " + Token.objects.get_or_create(user=user)[0].key)

    def charge(self, month, year=2026, amount=10000):
        return RentCharge.objects.create(tenant=self.tenant, month=month, year=year, due_date=timezone.localdate() + timedelta(days=5), amount=Decimal(amount))


class PaymentTests(Base):
    def pay(self, trans, amount, ref=None, shortcode="123456"):
        return self.client.post(f"/api/pay/c2b/{self.ps.callback_token}/confirmation/", {
            "TransID": trans, "TransAmount": str(amount), "BillRefNumber": ref or self.tenant.payment_ref, "BusinessShortCode": shortcode, "MSISDN": "254700000000"}, format="json")

    def test_payment_goes_to_oldest_charge_first(self):
        oct_, nov = self.charge(10), self.charge(11)
        self.assertEqual(self.pay("ABC1", 15000).status_code, 200)
        oct_.refresh_from_db(); nov.refresh_from_db()
        self.assertEqual((oct_.paid, nov.paid), (Decimal("10000"), Decimal("5000")))

    def test_same_receipt_is_not_counted_twice(self):
        self.charge(10); self.pay("DUP1", 5000); self.pay("DUP1", 5000)
        self.assertEqual(Payment.objects.filter(receipt="DUP1").count(), 1)

    def test_payment_for_another_paybill_is_ignored(self):
        self.charge(10); self.pay("WRONG1", 5000, shortcode="999999")
        self.assertEqual(Payment.objects.count(), 0)

    def test_unknown_account_reference_is_ignored(self):
        self.charge(10); self.pay("NOREF1", 5000, ref="NOPE")
        self.assertEqual(Payment.objects.count(), 0)

    def test_record_cash_payment_updates_balance_and_notifies_tenant(self):
        c = self.charge(10); self.login(self.manager)
        r = self.client.post("/api/payments/record/", {"tenant": self.tenant.id, "amount": 10000, "method": "Cash"}, format="json")
        self.assertEqual(r.status_code, 201)
        c.refresh_from_db()
        self.assertEqual(c.paid, Decimal("10000"))
        self.assertTrue(Notification.objects.filter(user=self.tenant.user, title="Payment recorded").exists())


class AccessTests(Base):
    def test_other_landlord_sees_nothing_of_mine(self):
        self.login(self.other)
        self.assertEqual(self.client.get("/api/properties/").json(), [])
        self.assertEqual(self.client.get("/api/tenants/").json()["tenants"], [])

    def test_manager_sees_assigned_property(self):
        self.login(self.manager)
        self.assertEqual([p["name"] for p in self.client.get("/api/properties/").json()], ["HW"])

    def test_tenant_cannot_create_property(self):
        self.login(self.tenant.user)
        r = self.client.post("/api/properties/", {"name": "X", "location": "Y", "types": [{"type": "Studio", "count": 1, "price": 1}]}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_tenant_can_only_message_their_own_landlord_and_manager(self):
        self.login(self.tenant.user)
        ids = {c["id"] for c in self.client.get("/api/contacts/").json()}
        self.assertEqual(ids, {self.landlord.id, self.manager.id})
        r = self.client.post("/api/messages/", {"to": self.other.id, "body": "hi"}, format="json")
        self.assertEqual(r.status_code, 400)


class PasswordResetTests(Base):
    def test_landlord_can_reset_own_tenants_password(self):
        self.login(self.landlord)
        r = self.client.post(f"/api/users/{self.tenant.user.id}/reset-password/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["temp_password"])
        self.tenant.user.refresh_from_db()
        self.assertTrue(self.tenant.user.must_change_password)

    def test_landlord_cannot_reset_someone_elses_tenant(self):
        self.login(self.other)
        self.assertEqual(self.client.post(f"/api/users/{self.tenant.user.id}/reset-password/").status_code, 400)

    def test_limited_manager_cannot_reset_passwords(self):
        self.manager.manager_scope = "maintenance"; self.manager.save(); self.login(self.manager)
        self.assertEqual(self.client.post(f"/api/users/{self.tenant.user.id}/reset-password/").status_code, 403)

    def test_first_sign_in_forces_new_password(self):
        u = self.tenant.user; u.must_change_password = True; u.set_password("Temp-1234567"); u.save(); self.login(u)
        r = self.client.post("/api/auth/change-password/", {"currentPassword": "Temp-1234567", "password": "My-new-password-1", "confirmPassword": "My-new-password-1"}, format="json")
        self.assertEqual(r.status_code, 200)
        u.refresh_from_db()
        self.assertFalse(u.must_change_password)


class LifecycleTests(Base):
    def test_move_out_frees_the_unit_and_keeps_history(self):
        self.login(self.landlord)
        self.assertEqual(self.client.post(f"/api/tenants/{self.tenant.id}/move-out/").status_code, 200)
        self.tenant.refresh_from_db(); self.tenant.user.refresh_from_db()
        self.assertIsNone(self.tenant.unit)
        self.assertFalse(self.tenant.user.is_active)

    def test_cannot_delete_property_with_tenants(self):
        self.login(self.landlord)
        self.assertEqual(self.client.delete(f"/api/properties/{self.prop.id}/").status_code, 400)

    def test_approved_relocation_moves_tenant(self):
        new = Unit.objects.create(property=self.prop, name="U2", house_type="1 Bedroom", rent=Decimal("11000"))
        rq = RelocationRequest.objects.create(tenant=self.tenant, move_type="another-unit", move_date=timezone.localdate(), new_unit=new)
        self.login(self.landlord)
        self.assertEqual(self.client.patch(f"/api/relocations/{rq.id}/", {"status": "approved"}, format="json").status_code, 200)
        self.tenant.refresh_from_db()
        self.assertEqual(self.tenant.unit_id, new.id)


class SubscriptionTests(Base):
    def test_plan_unit_cap_is_enforced(self):
        now = timezone.now()
        Subscription.objects.create(landlord=self.landlord, trial_ends=now - timedelta(days=30), paid_until=now + timedelta(days=10), covered_units=1)
        self.login(self.landlord)
        r = self.client.post("/api/properties/", {"name": "New", "location": "X", "types": [{"type": "Studio", "count": 5, "price": 1000}]}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_expired_subscription_blocks_new_properties(self):
        now = timezone.now()
        Subscription.objects.create(landlord=self.landlord, trial_ends=now - timedelta(days=60), paid_until=now - timedelta(days=30), covered_units=50)
        self.login(self.landlord)
        r = self.client.post("/api/properties/", {"name": "New", "location": "X", "types": [{"type": "Studio", "count": 1, "price": 1000}]}, format="json")
        self.assertEqual(r.status_code, 402)


@override_settings(RENT_PAY_MODE="test")
class RentPromptTests(Base):
    def test_tenant_enters_phone_gets_prompt_and_approving_pays_rent(self):
        c = self.charge(10); self.login(self.tenant.user)
        r = self.client.post("/api/rent/pay/", {"phone": "0712345678", "amount": 10000}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["mode"], "test")
        done = self.client.post(f"/api/rent/pay/{r.json()['id']}/confirm/", {"approve": True}, format="json").json()
        self.assertEqual(done["status"], "paid")
        c.refresh_from_db()
        self.assertEqual(c.paid, Decimal("10000"))
        self.assertTrue(Notification.objects.filter(user=self.landlord, title__contains="paid rent").exists())

    def test_a_phone_number_is_required_and_must_be_valid(self):
        self.charge(10); self.login(self.tenant.user)
        self.assertEqual(self.client.post("/api/rent/pay/", {"amount": 5000}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/rent/pay/", {"phone": "12345", "amount": 5000}, format="json").status_code, 400)

    def test_cancelled_prompt_charges_nothing(self):
        c = self.charge(10); self.login(self.tenant.user)
        r = self.client.post("/api/rent/pay/", {"phone": "0712345678", "amount": 10000}, format="json").json()
        self.client.post(f"/api/rent/pay/{r['id']}/confirm/", {"approve": False}, format="json")
        c.refresh_from_db()
        self.assertEqual(c.paid, Decimal("0"))

    def test_only_tenants_can_pay_rent(self):
        self.login(self.landlord)
        self.assertEqual(self.client.post("/api/rent/pay/", {"phone": "0712345678", "amount": 100}, format="json").status_code, 403)


class ReportAndChargeTests(Base):
    def test_tenant_with_no_charge_is_listed_as_unpaid(self):
        self.login(self.landlord); today = timezone.localdate()
        rows = self.client.get(f"/api/reports/payments/?month={today.month}&year={today.year}").json()["rows"]
        self.assertEqual([r["status"] for r in rows], ["unbilled"])

    def test_landlord_can_edit_a_charge_but_not_below_what_was_paid(self):
        c = self.charge(10); c.paid = Decimal("4000"); c.save(); self.login(self.landlord)
        self.assertEqual(self.client.patch(f"/api/charges/{c.id}/", {"amount": 12000}, format="json").status_code, 200)
        self.assertEqual(self.client.patch(f"/api/charges/{c.id}/", {"amount": 1000}, format="json").status_code, 400)

    def test_manager_cannot_edit_charges(self):
        c = self.charge(10); self.login(self.manager)
        self.assertEqual(self.client.patch(f"/api/charges/{c.id}/", {"amount": 1}, format="json").status_code, 403)

    def test_till_number_can_be_seven_digits(self):
        self.login(self.landlord)
        r = self.client.put("/api/payment-settings/", {"shortCode": "5123456", "bankName": "", "bankAccountName": "", "bankAccountNumber": ""}, format="json")
        self.assertEqual(r.status_code, 200)


class ManagerFlowTests(Base):
    def test_landlord_can_terminate_a_manager_and_the_manager_is_alerted(self):
        self.login(self.landlord)
        r = self.client.post(f"/api/managers/{self.manager.id}/terminate/", {"reason": "Contract ended"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(self.prop.managers.filter(pk=self.manager.pk).exists())
        self.assertTrue(Notification.objects.filter(user=self.manager, title__contains="ended").exists())

    def test_manager_can_ask_to_manage_only_an_apartment_without_a_manager(self):
        free = Property.objects.create(owner=self.other, name="Free", location="X")
        self.login(self.manager)
        self.assertEqual(self.client.post("/api/manager-requests/", {"property": self.prop.id}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/manager-requests/", {"property": free.id}, format="json").status_code, 201)
        rid = ManagerRequest.objects.get().id
        self.login(self.other)
        self.assertEqual(self.client.patch(f"/api/manager-requests/{rid}/", {"status": "approved"}, format="json").status_code, 200)
        self.assertTrue(free.managers.filter(pk=self.manager.pk).exists())

    def test_landlord_can_add_a_listed_manager_to_a_property(self):
        lister = User.objects.create_user("listed@x.com", "Passw0rd-long-1", name="Lister", role="manager", listed=True)
        self.login(self.landlord)
        r = self.client.post("/api/managers/assign/", {"manager": lister.id, "property": self.prop.id}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(self.prop.managers.filter(pk=lister.pk).exists())


@override_settings(RENT_PAY_MODE="live", MPESA_ENV="production", PUBLIC_API_ORIGIN="https://example.com")
class LivePromptTests(Base):
    def setUp(self):
        super().setUp()
        self.ps.consumer_key, self.ps.consumer_secret, self.ps.passkey = "k", "s", "p"; self.ps.save()

    def test_prompt_goes_to_the_typed_phone_and_the_report_updates_when_paid(self):
        from .views import rent_secret
        c = self.charge(10); self.login(self.tenant.user)
        with patch("core.views.daraja.stk_push", return_value={"CheckoutRequestID": "ws_CO_123"}) as push:
            r = self.client.post("/api/rent/pay/", {"phone": "0712345678", "amount": 10000}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["mode"], "live")
        self.assertEqual(push.call_args[0][0], "254712345678")            # the number the tenant typed gets the prompt
        cb = {"Body": {"stkCallback": {"CheckoutRequestID": "ws_CO_123", "ResultCode": 0, "CallbackMetadata": {"Item": [{"Name": "MpesaReceiptNumber", "Value": "QWE123"}]}}}}
        self.client.credentials()
        self.assertEqual(self.client.post(f"/api/pay/rent/{rent_secret()}/", cb, format="json").status_code, 200)
        c.refresh_from_db()
        self.assertEqual(c.paid, Decimal("10000"))
        self.login(self.landlord)
        rows = self.client.get("/api/reports/payments/?month=10&year=2026").json()["rows"]
        self.assertEqual([x["status"] for x in rows], ["paid"])

    def test_declined_prompt_leaves_rent_unpaid(self):
        from .views import rent_secret
        c = self.charge(10); self.login(self.tenant.user)
        with patch("core.views.daraja.stk_push", return_value={"CheckoutRequestID": "ws_CO_999"}):
            self.client.post("/api/rent/pay/", {"phone": "0712345678", "amount": 10000}, format="json")
        self.client.credentials()
        self.client.post(f"/api/pay/rent/{rent_secret()}/", {"Body": {"stkCallback": {"CheckoutRequestID": "ws_CO_999", "ResultCode": 1032, "ResultDesc": "Request cancelled by user"}}}, format="json")
        c.refresh_from_db()
        self.assertEqual(c.paid, Decimal("0"))


@override_settings(RENT_PAY_MODE="live", MPESA_ENV="production", PUBLIC_API_ORIGIN="https://example.com")
class LiveNotReadyTests(Base):
    def test_missing_setup_gives_a_clear_message_not_a_fake_prompt(self):
        self.charge(10); self.login(self.tenant.user)
        r = self.client.post("/api/rent/pay/", {"phone": "0712345678", "amount": 10000}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("not available yet", r.json()["detail"])
        self.assertEqual(RentAttempt.objects.count(), 0)