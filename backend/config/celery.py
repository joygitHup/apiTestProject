"""Celery 应用入口。"""
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("apitest")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
