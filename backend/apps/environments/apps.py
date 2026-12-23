from django.apps import AppConfig


class EnvironmentsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.environments"
    verbose_name = "环境配置"

    def ready(self):
        from apps.environments import signals  # noqa: F401
