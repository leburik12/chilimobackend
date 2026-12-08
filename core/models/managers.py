"""
QuerySet managers shared across the codebase.

Design:
- `SoftDeleteQuerySet` adds `.alive()`, `.dead()`, `.soft_delete()`.
- `SoftDeleteManager` is built via `Manager.from_queryset(SoftDeleteQuerySet)`,
  so every queryset it produces IS a `SoftDeleteQuerySet` and `.alive()`
  works on the chain.
- `AllObjectsManager` sees everything, including soft-deleted rows.

The `SoftDeleteModel` base class (see base.py) assigns `SoftDeleteManager`
as the default manager, so every soft-delete-aware model gets `.alive()`
automatically — no subclass needs to remember.
"""
from django.db import models
from django.utils import timezone


class SoftDeleteQuerySet(models.QuerySet):
    """QuerySet with awareness of `deleted_at`."""

    def alive(self):
        return self.filter(deleted_at__isnull=True)

    def dead(self):
        return self.filter(deleted_at__isnull=False)

    def soft_delete(self):
        return self.update(deleted_at=timezone.now())


SoftDeleteManager = models.Manager.from_queryset(SoftDeleteQuerySet)
AllObjectsManager = models.Manager.from_queryset(SoftDeleteQuerySet)
