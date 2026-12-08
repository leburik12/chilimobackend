"""Serializers for the partner listing wizard."""

from rest_framework import serializers


class PropertyCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    type_id = serializers.UUIDField()
    family_id = serializers.UUIDField()
    country = serializers.CharField(max_length=2)
    destination_id = serializers.UUIDField()
    location_lat = serializers.FloatField()
    location_lng = serializers.FloatField()


class PropertyUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, required=False)
    name_am = serializers.CharField(max_length=200, required=False, allow_blank=True)
    star_rating = serializers.IntegerField(
        min_value=1, max_value=5, required=False, allow_null=True
    )
    star_source = serializers.ChoiceField(
        choices=["official", "self", "none"],
        required=False,
    )
    city = serializers.CharField(max_length=120, required=False, allow_blank=True)
    street_address = serializers.CharField(
        max_length=240, required=False, allow_blank=True
    )
    contract_currency = serializers.CharField(max_length=3, required=False)


class PropertyContentSerializer(serializers.Serializer):
    locale = serializers.CharField(max_length=8, default="en")
    summary = serializers.CharField(
        max_length=200, required=False, allow_blank=True, default=""
    )
    description = serializers.CharField(required=False, allow_blank=True, default="")
    neighbourhood = serializers.CharField(required=False, allow_blank=True, default="")


class PropertyBriefSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.SlugField()
    name = serializers.CharField()
    status = serializers.CharField()
    quality_score = serializers.IntegerField()
    destination = serializers.DictField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()
