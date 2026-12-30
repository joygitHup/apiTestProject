from django.apps import AppConfig


class UiAutoConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.uiauto"
    verbose_name = "UI 自动化"
