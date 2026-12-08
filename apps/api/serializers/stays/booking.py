"""Write serializer for the booking creation endpoint."""

from rest_framework import serializers


class BookStayRequestSerializer(serializers.Serializer):
    room_type_id = serializers.UUIDField()
    rate_plan_id = serializers.UUIDField()
    checkin = serializers.DateField()
    checkout = serializers.DateField()
    adults = serializers.IntegerField(min_value=1, max_value=10)
    children = serializers.IntegerField(min_value=0, max_value=10, default=0)
    guest_email = serializers.EmailField()
    guest_phone = serializers.CharField(max_length=32, required=False, default="")
    lead_guest_name = serializers.CharField(max_length=200)

    def validate(self, attrs):
        if attrs["checkin"] >= attrs["checkout"]:
            raise serializers.ValidationError(
                {"checkout": "checkout must be after checkin."}
            )
        return attrs


class BookStayResponseSerializer(serializers.Serializer):
    order_ref = serializers.CharField()
    hold_ids = serializers.ListField(child=serializers.UUIDField())
    expires_at = serializers.DateTimeField()
    total_minor = serializers.IntegerField()
    currency = serializers.CharField()
    checkin = serializers.DateField()
    checkout = serializers.DateField()
    breakdown = serializers.DictField()
