from rest_framework import serializers
from .models import (User, Property, Unit, Tenant, Payment, MaintenanceRequest,
                     ExtensionRequest, RelocationRequest)

tname = lambda t: t.user.get_full_name() or t.user.username
uname = lambda t: str(t.unit) if t.unit else ""


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "email", "phone", "role"]


class UnitSerializer(serializers.ModelSerializer):
    vacant = serializers.SerializerMethodField()
    def get_vacant(self, o): return not o.tenants.exists()
    class Meta:
        model = Unit
        fields = "__all__"


class PropertySerializer(serializers.ModelSerializer):
    units = UnitSerializer(many=True, read_only=True)
    managers_info = serializers.SerializerMethodField()
    def get_managers_info(self, o):
        return [{"id": m.id, "name": m.get_full_name() or m.username, "username": m.username} for m in o.managers.all()]
    class Meta:
        model = Property
        fields = ["id", "name", "location", "owner", "units", "managers_info"]
        read_only_fields = ["owner"]


class TenantSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    unit_name = serializers.SerializerMethodField()
    rent = serializers.SerializerMethodField()
    phone = serializers.CharField(source="user.phone", read_only=True)
    def get_name(self, o): return tname(o)
    def get_unit_name(self, o): return uname(o)
    def get_rent(self, o): return str(o.unit.rent) if o.unit else "0"
    class Meta:
        model = Tenant
        fields = ["id", "name", "phone", "unit", "unit_name", "rent", "payment_ref"]


class TInfo(serializers.ModelSerializer):
    """Adds tenant/unit names to anything that belongs to a tenant."""
    tenant_name = serializers.SerializerMethodField()
    unit_name = serializers.SerializerMethodField()
    def get_tenant_name(self, o): return tname(o.tenant)
    def get_unit_name(self, o): return uname(o.tenant)


class PaymentSerializer(TInfo):
    property_name = serializers.SerializerMethodField()
    def get_property_name(self, o): return o.tenant.unit.property.name if o.tenant.unit else ""
    class Meta:
        model = Payment
        fields = "__all__"
        read_only_fields = ["tenant", "checkout_request_id", "mpesa_receipt", "status"]


class MaintenanceSerializer(TInfo):
    class Meta:
        model = MaintenanceRequest
        fields = "__all__"
        read_only_fields = ["tenant"]


class ExtensionSerializer(TInfo):
    class Meta:
        model = ExtensionRequest
        fields = "__all__"
        read_only_fields = ["tenant"]


class RelocationSerializer(TInfo):
    new_unit_name = serializers.SerializerMethodField()
    def get_new_unit_name(self, o): return str(o.new_unit) if o.new_unit else ""
    class Meta:
        model = RelocationRequest
        fields = "__all__"
        read_only_fields = ["tenant"]
