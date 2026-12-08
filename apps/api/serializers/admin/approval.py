"""Serializers for the admin approval endpoints."""

from rest_framework import serializers


class SubmittedPropertyCardSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    slug = serializers.SlugField()
    name = serializers.CharField()
    country = serializers.CharField()
    partner_name = serializers.CharField()
    partner_status = serializers.CharField()
    destination_name = serializers.CharField()
    type_code = serializers.CharField()
    family_code = serializers.CharField()
    status = serializers.CharField()
    submitted_at = serializers.DateTimeField()


class ApproveRequestSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class RequestChangesSerializer(serializers.Serializer):
    reason = serializers.CharField()


class RejectSerializer(serializers.Serializer):
    reason_code = serializers.ChoiceField(
        choices=[
            "fraud",
            "duplicate",
            "ineligible_property_type",
            "unable_to_verify_identity",
            "invalid_licence",
            "not_a_real_property",
        ]
    )
    reason_text = serializers.CharField(required=False, allow_blank=True, default="")
