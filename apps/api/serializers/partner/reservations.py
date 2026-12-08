"""Serializer for the partner reservations inbox."""

from rest_framework import serializers


class ReservationCardSerializer(serializers.Serializer):
    order_ref = serializers.CharField()
    item_status = serializers.CharField()
    checkin = serializers.DateField()
    checkout = serializers.DateField()
    nights = serializers.IntegerField()
    property_name = serializers.CharField()
    property_slug = serializers.CharField()
    room_type_name = serializers.CharField()
    rate_plan_name = serializers.CharField()
    guest_email = serializers.EmailField()
    guest_phone = serializers.CharField()
    adults = serializers.IntegerField()
    children = serializers.IntegerField()
    total_minor = serializers.IntegerField()
    currency = serializers.CharField()
    created_at = serializers.DateTimeField()
