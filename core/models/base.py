"""
Abstract base models. Every domain model inherits from at least UUIDModel
and TimeStampedModel.

Conventions enforced here (see docs/adr/0001, 0002):
- UUID primary keys — sequential IDs leak business intelligence.
- Timestamps on every row.
- Soft delete on catalogs, bookings, properties.
- Geography(Point, 4326) on every locatable entity, with a GiST index.
"""

import uuid

from django.contrib.gis.db import models as gis_models
from django.db import models
from django.utils import timezone
from django.contrib.postgres.indexes import GistIndex
from .managers import AllObjectsManager, SoftDeleteManager


class UUIDModel(models.Model):
    """UUID primary key."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class TimeStampedModel(models.Model):
    """created_at / updated_at on every row."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AuditModel(models.Model):
    """Who wrote this row. Populated by core.middleware.audit_actor."""

    created_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        db_constraint=False,
    )
    updated_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        db_constraint=False,
    )

    class Meta:
        abstract = True


class SoftDeleteModel(models.Model):
    """Soft delete — never hard-delete catalogs or bookings."""

    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    objects = SoftDeleteManager()  # default: sees deleted_at IS NULL via .alive()
    all_objects = AllObjectsManager()  # escape hatch: sees everything

    class Meta:
        abstract = True
        base_manager_name = "all_objects"  # ← REQUIRED by Django when a custom
        default_manager_name = "objects"  #   default manager filters rows

    def soft_delete(self) -> None:
        self.deleted_at = timezone.now()
        self.save(update_fields=["deleted_at", "updated_at"])

    def restore(self) -> None:
        self.deleted_at = None
        self.save(update_fields=["deleted_at", "updated_at"])


class VersionedModel(models.Model):
    """Optimistic lock. Writes must pass `version` in the WHERE clause."""

    version = models.PositiveIntegerField(default=1)

    class Meta:
        abstract = True


class LocatableModel(models.Model):
    """Any row with a real geography point. Distance queries in meters."""

    location = gis_models.PointField(geography=True, srid=4326, db_index=True)

    class Meta:
        abstract = True
        indexes = [GistIndex(fields=["location"], name="%(class)s_loc_gist")]
