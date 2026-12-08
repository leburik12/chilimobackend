"""
Read serializers — the card shape returned by search and list endpoints.

This serializer is deliberately flat and small: search returns ~20 cards,
each with the minimum a card needs. Detail endpoints use a different
serializer that returns the full property.
"""

from rest_framework import serializers


class PhotoRefSerializer(serializers.Serializer):
    storage_key = serializers.CharField(allow_null=True)
    storage_bucket = serializers.CharField(allow_null=True)


class DestinationRefSerializer(serializers.Serializer):
    slug = serializers.CharField()
    name = serializers.CharField()
    country = serializers.CharField()


class PriceSerializer(serializers.Serializer):
    currency = serializers.CharField(max_length=3)
    total_minor = serializers.IntegerField()
    per_night_minor = serializers.IntegerField()
    nights = serializers.IntegerField()


class PropertyCardSerializer(serializers.Serializer):
    """One card in the search results list."""

    id = serializers.UUIDField()
    slug = serializers.SlugField()
    name = serializers.CharField()
    type = serializers.CharField(allow_null=True)
    family = serializers.CharField(allow_null=True)
    star_rating = serializers.IntegerField(allow_null=True)
    star_source = serializers.CharField()
    destination = DestinationRefSerializer()
    cover_photo = PhotoRefSerializer(allow_null=True)
    quality_score = serializers.IntegerField()
    distance_m = serializers.IntegerField(allow_null=True)
    checkin = serializers.DateField()
    checkout = serializers.DateField()
    price = PriceSerializer()


class SearchMetaSerializer(serializers.Serializer):
    """Search metadata that helps the frontend know what it received."""

    count = serializers.IntegerField()
    checkin = serializers.DateField()
    checkout = serializers.DateField()
    adults = serializers.IntegerField()
    children = serializers.IntegerField()
    anchor = serializers.DictField(allow_null=True)
    radius_m = serializers.IntegerField(allow_null=True)
