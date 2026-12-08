"""Celery app — background jobs (hold sweeper, payouts, notifications)."""

import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")
app = Celery("chilimo")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
