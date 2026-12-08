"""Read serializers for the property detail endpoint."""

from rest_framework import serializers


class PhotoSerializer(serializers.Serializer):
    storage_key = serializers.CharField()
    storage_bucket = serializers.CharField()


class PhotoCategorizedSerializer(serializers.Serializer):
    storage_key = serializers.CharField()
    storage_bucket = serializers.CharField()
    category = serializers.CharField()


class AmenitySerializer(serializers.Serializer):
    code = serializers.CharField()
    label = serializers.CharField()


class FeeSerializer(serializers.Serializer):
    fee_type = serializers.CharField()
    label = serializers.CharField()
    basis = serializers.CharField()
    amount_minor = serializers.IntegerField()
    currency = serializers.CharField()


class CancellationSerializer(serializers.Serializer):
    name = serializers.CharField()
    is_refundable = serializers.BooleanField()
    no_show_charge = serializers.CharField()
    tiers = serializers.ListField()


class PriceSnapshotSerializer(serializers.Serializer):
    currency = serializers.CharField()
    lines = serializers.ListField()
    subtotal_minor = serializers.IntegerField()
    taxes_minor = serializers.IntegerField()
    fees_minor = serializers.IntegerField()
    discount_minor = serializers.IntegerField()
    total_minor = serializers.IntegerField()
    nights = serializers.IntegerField()
    guests_adults = serializers.IntegerField()
    guests_children = serializers.IntegerField()
    checkin = serializers.DateField()
    checkout = serializers.DateField()


class RatePlanSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    meal_plan = serializers.CharField()
    payment_model = serializers.CharField()
    cancellation = CancellationSerializer()
    price = PriceSnapshotSerializer()
    remaining_units = serializers.IntegerField(allow_null=True)


class RoomTypeSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    max_adults = serializers.IntegerField()
    max_children = serializers.IntegerField()
    max_occupancy = serializers.IntegerField()
    size_sqm = serializers.IntegerField(allow_null=True)
    bathroom_type = serializers.CharField()
    amenities = AmenitySerializer(many=True)
    bed_configs = serializers.ListField()
    photos = PhotoCategorizedSerializer(many=True)
    rate_plans = RatePlanSerializer(many=True)


class PropertyContentSerializer(serializers.Serializer):
    locale = serializers.CharField()
    summary = serializers.CharField()
    description = serializers.CharField()
    neighbourhood = serializers.CharField()


class DestinationBriefSerializer(serializers.Serializer):
    slug = serializers.CharField()
    name = serializers.CharField()
    country = serializers.CharField()


class LandmarkBriefSerializer(serializers.Serializer):
    type = serializers.CharField()
    name = serializers.CharField()
    distance_m = serializers.IntegerField()


class PropertyDetailSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.SlugField()
    name = serializers.CharField()
    name_am = serializers.CharField()
    type = serializers.CharField(allow_null=True)
    family = serializers.CharField(allow_null=True)
    star_rating = serializers.IntegerField(allow_null=True)
    star_source = serializers.CharField()
    destination = DestinationBriefSerializer()
    country = serializers.CharField()
    city = serializers.CharField()
    location = serializers.DictField()  # {"lat": ..., "lng": ...}
    location_accuracy_m = serializers.IntegerField()
    contract_currency = serializers.CharField()
    quality_score = serializers.IntegerField()
    content = PropertyContentSerializer(many=True)
    amenities = AmenitySerializer(many=True)
    fees = FeeSerializer(many=True)
    photos = PhotoSerializer(many=True)
    rooms = RoomTypeSerializer(many=True)
    nearby_landmarks = LandmarkBriefSerializer(many=True)
