"""Serializers for the partner ARI calendar."""

from rest_framework import serializers


class InventoryNightReadSerializer(serializers.Serializer):
    night_date = serializers.DateField()
    units_total = serializers.IntegerField()
    units_sold = serializers.IntegerField()
    units_held = serializers.IntegerField()
    closed = serializers.BooleanField()


class RateNightReadSerializer(serializers.Serializer):
    night_date = serializers.DateField()
    price_1_minor = serializers.IntegerField()
    price_2_minor = serializers.IntegerField(allow_null=True)
    price_3_minor = serializers.IntegerField(allow_null=True)
    price_4_minor = serializers.IntegerField(allow_null=True)
    currency = serializers.CharField()
    min_stay = serializers.IntegerField()
    max_stay = serializers.IntegerField(allow_null=True)
    closed_to_arrival = serializers.BooleanField()
    closed_to_departure = serializers.BooleanField()
    closed = serializers.BooleanField()


class CalendarReadSerializer(serializers.Serializer):
    room_type_id = serializers.UUIDField()
    room_type_name = serializers.CharField()
    rate_plan_id = serializers.UUIDField(allow_null=True)
    rate_plan_name = serializers.CharField(allow_null=True)
    inventory = InventoryNightReadSerializer(many=True)
    rates = RateNightReadSerializer(many=True)


class BulkCalendarEditSerializer(serializers.Serializer):
    """Apply a bulk edit across a date range for one room type / rate plan."""

    room_type_id = serializers.UUIDField()
    rate_plan_id = serializers.UUIDField(required=False, allow_null=True)
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    days_of_week = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=6),
        required=False,
        default=list,
    )
    units_total = serializers.IntegerField(min_value=0, required=False)
    price_1_minor = serializers.IntegerField(min_value=0, required=False)
    price_2_minor = serializers.IntegerField(
        min_value=0, required=False, allow_null=True
    )
    min_stay = serializers.IntegerField(min_value=1, required=False)
    closed = serializers.BooleanField(required=False)

    def validate(self, attrs):
        if attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError(
                {"date_to": "date_to must be on or after date_from."}
            )
        return attrs
