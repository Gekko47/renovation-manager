"""Project package; ensures Celery app is loaded."""

from config.celery import app as celery_app

__all__ = ["celery_app"]
