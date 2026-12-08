"""Config package — makes Celery auto-load."""

from .celery import app as celery_app

__all__ = ("celery_app",)
